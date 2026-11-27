import json
from datetime import timedelta
from functools import wraps

from django.db import DatabaseError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

# Compatibility alias for existing provider fixtures; execution lives in services.
from . import providers
from .catalogue_sync import ensure_catalogue
from . import addresses
from .models import Conversation, RateWindow
from .workflow import InputError, public_state


def guarded(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except InputError as error:
            return JsonResponse({'error': error.message}, status=error.status)
        except (ValueError, TypeError, UnicodeDecodeError):
            return JsonResponse({'error': 'Проверьте формат запроса.'}, status=400)
        except DatabaseError:
            return JsonResponse({'error': 'Сервис временно недоступен. Попробуйте позже.'}, status=503)
    return wrapped


def rate(request, purpose, limit):
    now = timezone.now()
    bucket = now.strftime('%Y-%m-%dT%H')
    # REMOTE_ADDR comes from the server; untrusted forwarding headers are ignored.
    key = salted_hmac('skaya-rate', purpose + bucket + request.META.get('REMOTE_ADDR', '')).hexdigest()
    with transaction.atomic():
        RateWindow.objects.get_or_create(key=key, defaults={'expires_at': now + timedelta(hours=2)})
        row = RateWindow.objects.select_for_update().get(key=key)
        if row.count >= limit:
            raise InputError('Слишком много запросов. Попробуйте позже.', 429)
        row.count += 1
        row.save(update_fields=['count'])


def conversation_for(request, create=False):
    cid = request.session.get('cid')
    if cid:
        try:
            return Conversation.objects.get(pk=cid)
        except (Conversation.DoesNotExist, ValueError):
            pass
    if not create:
        raise InputError('Обновите страницу, чтобы восстановить диалог.', 409)
    rate(request, 'conversation', 60)
    conversation = Conversation.objects.create()
    request.session['cid'] = str(conversation.id)
    return conversation


@require_GET
@never_cache
@ensure_csrf_cookie
@guarded
def session(request):
    ensure_catalogue()
    return JsonResponse(public_state(conversation_for(request, create=True)))


@require_GET
@never_cache
@guarded
def address_suggestions(request):
    rate(request, 'address-suggest', 120)
    return JsonResponse({'items': addresses.suggestions(request.GET.get('q', ''), request.GET.get('housing', 'flat'))})


@require_POST
@never_cache
@guarded
def event(request):
    if request.content_type != 'application/json' or len(request.body) > 12000:
        raise InputError('Ожидается небольшой JSON-запрос.')
    payload = json.loads(request.body)
    if not isinstance(payload, dict) or set(payload) - {'action', 'data', 'revision'}:
        raise InputError('Некорректные поля запроса.')
    action, data, revision = payload.get('action'), payload.get('data', {}), payload.get('revision')
    conversation = conversation_for(request)
    if action == 'reset':
        if not isinstance(revision, int) or isinstance(revision, bool) or revision != conversation.revision:
            return JsonResponse({'error': 'Диалог изменился. Состояние обновлено.', **public_state(conversation)}, status=409)
        rate(request, 'conversation', 60)
        fresh = Conversation.objects.create()
        request.session.cycle_key()
        request.session['cid'] = str(fresh.id)
        return JsonResponse(public_state(fresh))
    from .services import execute_event
    try:
        result = execute_event(conversation, action, data, revision, lambda purpose, limit: rate(request, purpose, limit))
    except InputError as error:
        if error.status == 409:
            conversation.refresh_from_db()
            return JsonResponse({'error': error.message, **public_state(conversation)}, status=409)
        raise
    return JsonResponse(result)
