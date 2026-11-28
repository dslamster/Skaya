"""Private owner API. Every resource performs server authorization before reading data."""
import json
import logging
from datetime import datetime, timedelta
from functools import wraps
from uuid import UUID
from django.db import DatabaseError, connection
from django.db.models import Q, Sum, Count, BooleanField
from django.db.models.expressions import RawSQL
from django.db.models.functions import Coalesce
from django.http import JsonResponse, HttpResponse
from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from . import skydmin_auth as auth, model_keys, conversation_analysis as analysis
from .models import (Conversation, ConversationAnalysis, ModelKey, ModelUsage, SkayaPolicy,
    SkydminAccount, SkydminAudit, McpAccess)
from .workflow import InputError
from . import assistant_instructions
from . import moderation


def endpoint(methods=('GET',), protected=True):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            try:
                if protected and not auth.current_session(request):
                    raise InputError('Войдите в панель управления.', 401)
                return view(request, *args, **kwargs)
            except InputError as error:
                return JsonResponse({'error': error.message}, status=error.status)
            except (ValueError, TypeError, UnicodeError):
                return JsonResponse({'error': 'Проверьте формат запроса.'}, status=400)
            except RequestDataTooBig:
                return JsonResponse({'error': 'Запрос слишком большой.'}, status=413)
            except DatabaseError:
                return JsonResponse({'error': 'База временно недоступна. Повторите позже.'}, status=503)
            except Exception:
                # No payload, exception text, traceback locals, credentials or OTP in logs.
                logging.getLogger(__name__).error('Skydmin operation failed')
                return JsonResponse({'error': 'Операция временно недоступна.'}, status=500)
        return require_http_methods(methods)(never_cache(ensure_csrf_cookie(wrapped)))
    return decorate


def payload(request, max_bytes=14000):
    if request.content_type != 'application/json' or len(request.body) > max_bytes:
        raise InputError('Ожидается небольшой JSON-запрос.')
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise InputError('Некорректный запрос.')
    return data


@endpoint(('GET', 'POST'))
def instructions(request):
    if request.method == 'POST':
        assistant_instructions.mutate(payload(request, max_bytes=105000))
    return JsonResponse(assistant_instructions.snapshot())


def period(request):
    result = {}
    for param, lookup, extra in [('from', 'created_at__gte', 0), ('to', 'created_at__lt', 1)]:
        value = request.GET.get(param)
        if value:
            point = timezone.make_aware(datetime.strptime(value, '%Y-%m-%d') + timedelta(days=extra))
            result[lookup] = point
    if result.get('created_at__gte') and result.get('created_at__lt') and result['created_at__gte'] >= result['created_at__lt']:
        raise InputError('Проверьте диапазон дат.')
    return result


def page_of(query, request, size=20):
    number = int(request.GET.get('page', '1'))
    if not 1 <= number <= 100000:
        raise InputError('Некорректный номер страницы.')
    count = query.count()
    return list(query[(number - 1) * size:number * size]), {'page': number, 'total': count, 'pages': max(1, (count + size - 1) // size)}


@endpoint(protected=False)
def session(request):
    account = SkydminAccount.objects.filter(pk=1).first()
    signed_in = bool(auth.current_session(request))
    return JsonResponse({'authenticated': signed_in, 'setup_required': not account or not account.password_hash,
        'email': auth.OWNER if signed_in else None,
        'mail_sandbox': bool(settings.DEBUG and settings.EMAIL_HOST in ('127.0.0.1', 'localhost') and settings.EMAIL_PORT == 1025)})


@endpoint(('POST',), protected=False)
def login_start(request):
    data = payload(request)
    if set(data) - {'email', 'password', 'recovery'}:
        raise InputError('Некорректные поля входа.')
    result, nonce = auth.start(request, data)
    response = JsonResponse(result)
    auth.set_cookie(response, auth.CHALLENGE_COOKIE, nonce, 300)
    return response


@endpoint(('POST',), protected=False)
def login_verify(request):
    data = payload(request)
    if set(data) - {'challenge', 'code', 'password'}:
        raise InputError('Некорректные поля входа.')
    raw = auth.verify(request, data)
    response = JsonResponse({'authenticated': True, 'email': auth.OWNER})
    auth.set_cookie(response, auth.COOKIE, raw, 8 * 3600)
    response.delete_cookie(auth.CHALLENGE_COOKIE, path=auth.COOKIE_PATH, samesite='Strict')
    return response


@endpoint(('POST',))
def logout(request):
    auth.SkydminSession.objects.filter(pk=auth.digest(request.COOKIES.get(auth.COOKIE, ''))).delete()
    model_keys.audit('auth.logout')
    response = JsonResponse({'ok': True})
    response.delete_cookie(auth.COOKIE, path=auth.COOKIE_PATH, samesite='Strict')
    return response


@endpoint(('GET', 'POST'))
def keys(request):
    model_keys.ensure_policy()
    if request.method == 'POST':
        model_keys.save_key(payload(request))
    items = [model_keys.public_key(key) for key in ModelKey.objects.filter(deleted_at=None).order_by('position', 'created_at')]
    return JsonResponse({'items': items, 'encryption_ready': model_keys.encryption_ready(), 'max_active': model_keys.MAX_ACTIVE})


@endpoint(('POST', 'DELETE'))
def key_detail(request, key_id):
    if request.method == 'DELETE':
        model_keys.delete_key(key_id)
    else:
        model_keys.save_key(payload(request), key_id)
    return JsonResponse({'ok': True})


@endpoint(('POST',))
def key_order(request):
    data = payload(request)
    if set(data) != {'ids'}:
        raise InputError('Ожидается список ключей.')
    model_keys.reorder(data['ids'])
    return JsonResponse({'ok': True})


@endpoint()
def billing(request):
    query = ModelUsage.objects.filter(**period(request))
    if request.GET.get('key'):
        query = query.filter(key_id=UUID(request.GET['key']))
    if request.GET.get('purpose'):
        if request.GET['purpose'] not in ('dialogue', 'analysis'):
            raise InputError('Некорректное назначение вызова.')
        query = query.filter(purpose=request.GET['purpose'])
    groups = list(query.values('key_id', 'key_label', 'provider', 'model', 'currency').annotate(
        unknown_cost=Count('id', filter=Q(cost=None)), errors=Count('id', filter=~Q(status='success')),
        calls=Count('id'), input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens'), cost=Sum('cost')).order_by('key_label'))
    totals = list(query.values('currency').annotate(unknown_cost=Count('id', filter=Q(cost=None)), cost=Sum('cost'), calls=Count('id')).order_by('currency'))
    rows, pagination = page_of(query.order_by('-created_at'), request)
    items = [{field: getattr(row, field) for field in ('id', 'created_at', 'key_label', 'provider', 'model', 'purpose', 'instructions_revision', 'status', 'input_tokens', 'output_tokens', 'cost', 'currency', 'latency_ms', 'error_code')} for row in rows]
    return JsonResponse({'totals': totals, 'groups': groups, 'items': items, **pagination,
        'first_record': ModelUsage.objects.order_by('created_at').values_list('created_at', flat=True).first()})


def conversation_item(row):
    result = analysis.facts(row)
    return {'id': row.id, 'created_at': row.created_at, 'last_activity_at': row.last_activity_at,
        'revision': row.revision, 'address': row.state.get('address', {}).get('name'), **result}


@endpoint()
def conversations(request):
    query = Conversation.objects.filter(revision__gt=0, **period(request))
    stage = request.GET.get('stage', '')
    if stage:
        if stage not in ('welcome', 'housing', 'address', 'needs', 'tariff', 'router', 'equipment', 'contact', 'confirm', 'done'):
            raise InputError('Некорректный этап.')
        query = query.filter(state__stage=stage)
    result = request.GET.get('result', '')
    if result == 'submitted':
        query = query.filter(application__isnull=False)
    elif result == 'unfinished':
        query = query.filter(application__isnull=True, last_activity_at__lt=timezone.now() - timedelta(hours=24))
    elif result == 'progress':
        query = query.filter(application__isnull=True).filter(Q(last_activity_at__gte=timezone.now() - timedelta(hours=24)) | Q(last_activity_at=None))
    elif result:
        raise InputError('Некорректный результат.')
    text = request.GET.get('q', '').strip()
    if len(text) > 120:
        raise InputError('Поисковая строка слишком длинная.')
    if text:
        # Search decoded JSON string values, not the serialized array containing \u escapes.
        # Both supported engines (MySQL 8+ and MariaDB 10.6+) implement JSON_TABLE.
        pattern = '%' + connection.ops.prep_for_like_query(text) + '%'
        query = query.annotate(message_match=RawSQL(
            "EXISTS (SELECT 1 FROM JSON_TABLE(config_conversation.messages, '$[*]' "
            "COLUMNS (body TEXT PATH '$.text' NULL ON EMPTY)) AS skaya_search "
            "WHERE skaya_search.body COLLATE utf8mb4_unicode_ci LIKE %s)",
            [pattern], output_field=BooleanField()))
        query = query.filter(Q(state__address__name__icontains=text) | Q(message_match=True))
    rows, pagination = page_of(query.annotate(activity=Coalesce('last_activity_at', 'created_at')).order_by('-activity', '-id'), request)
    return JsonResponse({'items': [conversation_item(row) for row in rows], **pagination})


@endpoint()
def conversation_detail(request, conversation_id):
    row = Conversation.objects.filter(pk=conversation_id).first()
    if not row:
        raise InputError('Разговор не найден.', 404)
    stored = ConversationAnalysis.objects.filter(conversation=row, revision=row.revision).first()
    messages = [{'role': item.get('role'), 'text': analysis.redact(moderation.message(item)['text']), 'at': item.get('at')} for item in row.messages]
    events = list(row.conversationevent_set.order_by('-created_at').values('action', 'channel', 'outcome', 'created_at')[:30])
    return JsonResponse({**conversation_item(row), 'messages': messages, 'events': events,
        'analysis': {'status': stored.status, 'source': stored.source, 'data': moderation.display(stored.data), 'created_at': stored.created_at} if stored else None,
        'baseline': moderation.display(analysis.baseline(row))})


@endpoint(('POST',))
def conversation_summary(request, conversation_id):
    auth.throttle(auth.OWNER, 'summary', 60, 3600)
    data = payload(request)
    if set(data) - {'revision', 'refresh'} or not isinstance(data.get('refresh', False), bool):
        raise InputError('Некорректные параметры анализа.')
    row = Conversation.objects.filter(pk=conversation_id).first()
    if not row:
        raise InputError('Разговор не найден.', 404)
    summary = analysis.analyse(row, data.get('revision'), data.get('refresh', False))
    return JsonResponse({'status': summary.status, 'source': summary.source, 'data': moderation.display(summary.data), 'created_at': summary.created_at})


@endpoint(('GET', 'POST'))
def mcp_settings(request):
    policy = model_keys.ensure_policy()
    if request.method == 'POST':
        data = payload(request)
        if set(data) != {'enabled', 'token_days'} or not isinstance(data['enabled'], bool) or isinstance(data['token_days'], bool) or not isinstance(data['token_days'], int) or not 1 <= data['token_days'] <= 30:
            raise InputError('Укажите срок новых ключей от 1 до 30 дней.')
        SkayaPolicy.objects.filter(pk=1).update(mcp_enabled=data['enabled'], mcp_token_days=data['token_days'])
        policy.refresh_from_db()
        model_keys.audit('mcp.settings', 'policy', **data)
    rows, pagination = page_of(McpAccess.objects.order_by('-created_at'), request)
    return JsonResponse({'enabled': policy.mcp_enabled, 'token_days': policy.mcp_token_days, **pagination,
        'items': [{'id': row.id, 'conversation_id': row.conversation_id, 'recipient': row.recipient, 'enabled': row.enabled,
            'expires_at': row.expires_at, 'created_at': row.created_at} for row in rows]})


@endpoint(('POST',))
def mcp_revoke(request, access_id):
    if not McpAccess.objects.filter(pk=access_id).update(enabled=False):
        raise InputError('Доступ не найден.', 404)
    model_keys.audit('mcp.revoked', access_id)
    return JsonResponse({'ok': True})


@endpoint()
def audit_log(request):
    rows, pagination = page_of(SkydminAudit.objects.filter(**period(request)).order_by('-created_at'), request)
    return JsonResponse({'items': [{'action': row.action, 'target': row.target, 'details': row.details, 'created_at': row.created_at} for row in rows], **pagination})
