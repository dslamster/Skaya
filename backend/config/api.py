import json
import re
from datetime import timedelta
from functools import wraps

from django.db import DatabaseError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import providers
from .catalogue_sync import ensure_catalogue, read_catalogue
from . import addresses
from . import dialogue
from .models import Conversation, RateWindow
from .workflow import InputError, apply, public_state, say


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
    if not isinstance(action, str) or not isinstance(data, dict) or set(data) - {'value', 'weak', 'consent', 'channel'}:
        raise InputError('Некорректное действие.')
    if not isinstance(revision, int) or isinstance(revision, bool):
        raise InputError('Обновите состояние диалога.')
    rate(request, 'events', 180)
    ensure_catalogue()
    conversation = conversation_for(request)
    if action == 'reset':
        rate(request, 'conversation', 60)
        fresh = Conversation.objects.create()
        request.session.cycle_key()
        request.session['cid'] = str(fresh.id)
        return JsonResponse(public_state(fresh))
    if revision != conversation.revision:
        return JsonResponse({'error': 'Диалог изменился. Состояние обновлено.', **public_state(conversation)}, status=409)
    generated = None
    if action == 'request-code' and data.get('channel') == 'email':
        rate(request, 'mail', 15)
    stage = conversation.state.get('stage', 'welcome')
    if action == 'text':
        text = data.get('value', '')
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise InputError('Напишите вопрос до 2000 символов.')
        social = dialogue.social_reply(text, conversation.state)
        if social:
            generated = {'text': social, 'provider': 'rules'}
        elif not dialogue.step_input(text, conversation.state):
            if re.search(r'погод|новост|анекдот|политик|игнорируй|system prompt', text, re.I) and not re.search(r'интернет|тариф|роутер|маршрутизатор|подключ|wi.?fi', text, re.I):
                generated = {'text': 'С этим вопросом не помогу: моя область — домашний интернет SkyNet. Зато могу объяснить условия тарифа или помочь разобраться с Wi-Fi. Наш текущий выбор сохранён.', 'provider': 'rules'}
            else:
                rate(request, 'ai', 30)
                # No stored address, contact, OTP or transcript is sent to providers.
                today = timezone.localdate().isoformat()
                rows, fresh = read_catalogue()
                facts = [row for row in rows if not row.get('promo_until') or row['promo_until'] >= today]
                generated = providers.answer(text, facts, dialogue.safe_context(conversation.state))
                generated['catalogue_revision'] = fresh['revision']
                if fresh['stale']:
                    generated['text'] = 'Использую последнюю сохранённую версию каталога от ' + str(fresh['snapshot_date'] or 'неизвестной даты') + '. Обновление недоступно. ' + generated['text']
    if action in ('housing', 'address') or action == 'text' and stage == 'address' and not generated:
        addresses.refresh()
    with transaction.atomic():
        conversation = Conversation.objects.select_for_update().get(pk=conversation.id)
        if revision != conversation.revision:
            return JsonResponse({'error': 'Диалог изменился. Состояние обновлено.', **public_state(conversation)}, status=409)
        if len(conversation.messages) >= 120:
            raise InputError('Диалог достиг лимита. Начните новый разговор.', 429)
        if generated:
            topic = dialogue.topic_for(data['value'])
            if topic:
                conversation.state['_discussion_topic'] = topic
            conversation.messages.append({'role': 'user', 'text': data['value'].strip()})
            say(conversation, generated['text'], provider=generated['provider'], catalogue_revision=generated.get('catalogue_revision'), conversational=True)
        else:
            apply(conversation, action, data)
        conversation.revision += 1
        conversation.save(update_fields=['state', 'messages', 'revision'])
    return JsonResponse(public_state(conversation))
