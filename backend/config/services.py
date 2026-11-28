"""Shared conversation actions for website and MCP. Transport never owns business rules."""
import re
from django.db import transaction
from django.utils import timezone
from . import providers, addresses, dialogue, moderation
from .catalogue_sync import ensure_catalogue, read_catalogue
from .models import Conversation, ConversationEvent
from .workflow import InputError, apply, public_state, say

LOGGED_ACTIONS = {'text', 'start', 'promo', 'tariff-topic', 'address-topic', 'mcp-intro', 'mcp-access',
    'router-topic', 'housing', 'edit-address', 'address', 'needs', 'tariff', 'router', 'equipment',
    'request-code', 'verify-code', 'application'}


def execute_event(conversation, action, data, revision, rate, guard=None, channel='web'):
    try:
        return _execute_event(conversation, action, data, revision, rate, guard, channel)
    except InputError:
        if isinstance(action, str) and action in LOGGED_ACTIONS:
            ConversationEvent.objects.create(conversation=conversation, action=action, channel=channel,
                stage_before=conversation.state.get('stage', 'welcome'), outcome='rejected')
        raise


def _execute_event(conversation, action, data, revision, rate, guard, channel):
    if not isinstance(action, str) or not isinstance(data, dict) or set(data) - {'value', 'weak', 'consent', 'channel'}:
        raise InputError('Некорректное действие.')
    if not isinstance(revision, int) or isinstance(revision, bool):
        raise InputError('Обновите состояние диалога.')
    rate('events', 180)
    if guard:
        with transaction.atomic():
            guard()
    ensure_catalogue()
    if revision != conversation.revision:
        raise InputError('Диалог изменился. Прочитайте текущее состояние и повторите действие.', 409)
    # Form values must not be silently rewritten: reject the input instead.
    if action != 'text' and moderation.contains(data.get('value')):
        raise InputError(moderation.RESPECT_REPLY)
    generated = None
    if action == 'request-code' and data.get('channel') == 'email':
        rate('mail', 15)
    stage = conversation.state.get('stage', 'welcome')
    if conversation.state.get('address', {}).get('source') == 'demo' and action not in ('address', 'housing', 'edit-address', 'mcp-intro', 'mcp-access'):
        generated = None
        action = 'edit-address'
    if action == 'text':
        text = data.get('value', '')
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise InputError('Напишите вопрос до 2000 символов.')
        social = dialogue.social_reply(text, conversation.state)
        if moderation.contains(text):
            data = {**data, 'value': moderation.mask(text)}
            generated = {'text': moderation.RESPECT_REPLY, 'provider':'rules', 'moderated':True}
        elif re.search(r'\bMCP\b', text, re.I):
            generated = {'text': 'Конечно! Пришлю адрес MCP-сервера и личный ключ на вашу почту. С ним ваш ИИ-агент сможет продолжить этот диалог со Скаей.', 'provider': 'rules', 'form': 'mcp'}
        elif social:
            generated = {'text': social, 'provider': 'rules'}
        elif not dialogue.step_input(text, conversation.state):
            if re.search(r'погод|новост|анекдот|политик|игнорируй|system prompt', text, re.I) and not re.search(r'интернет|тариф|роутер|маршрутизатор|подключ|wi.?fi', text, re.I):
                generated = {'text': 'С этим вопросом не помогу: моя область — домашний интернет SkyNet. Зато могу объяснить условия тарифа или помочь разобраться с Wi-Fi. Наш текущий выбор сохранён.', 'provider': 'rules'}
            else:
                rate('ai', 30)
                today = timezone.localdate().isoformat()
                rows, fresh = read_catalogue()
                facts = [row for row in rows if not row.get('promo_until') or row['promo_until'] >= today]
                generated = providers.answer(text, facts, dialogue.safe_context(conversation.state), conversation=conversation)
                generated['catalogue_revision'] = fresh['revision']
                if fresh['stale']:
                    generated['text'] = 'Использую последнюю сохранённую версию каталога от ' + str(fresh['snapshot_date'] or 'неизвестной даты') + '. Обновление недоступно. ' + generated['text']
    if action in ('housing', 'address') or action == 'text' and stage == 'address' and not generated:
        addresses.refresh()
    with transaction.atomic():
        if guard:
            guard()
        current = Conversation.objects.select_for_update().get(pk=conversation.pk)
        if revision != current.revision:
            raise InputError('Диалог изменился. Прочитайте текущее состояние и повторите действие.', 409)
        if len(current.messages) >= 120:
            raise InputError('Диалог достиг лимита. Начните новый разговор.', 429)
        previous_length = len(current.messages)
        stage_before = current.state.get('stage', 'welcome')
        if generated:
            topic = None if generated.get('moderated') else dialogue.topic_for(data['value'])
            if topic:
                current.state['_discussion_topic'] = topic
            current.messages.append({'role': 'user', 'text': moderation.mask(data['value'].strip())})
            say(current, generated['text'], provider=generated['provider'], catalogue_revision=generated.get('catalogue_revision'), conversational=True)
            if generated.get('form'):
                current.messages[-1]['form'] = generated['form']
        else:
            apply(current, action, data)
        current.revision += 1
        current.last_activity_at = timezone.now()
        for message in current.messages[previous_length:]:
            message.setdefault('at', current.last_activity_at.isoformat())
        current.save(update_fields=['state', 'messages', 'revision', 'last_activity_at'])
        ConversationEvent.objects.create(conversation=current, action=action, channel=channel,
            stage_before=stage_before, stage_after=current.state.get('stage', 'welcome'))
    return public_state(current)
