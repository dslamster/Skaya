"""MCP capabilities call the same services as the website; no alternate business flow."""
from datetime import timedelta
import hashlib
import json
import secrets
import uuid
import re
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from . import addresses, mailing
from .catalogue_sync import ensure_catalogue, read_catalogue
from .mcp_access import active, consume
from .models import Conversation, McpConfirmation, MailDelivery
from .services import execute_event
from .workflow import InputError, application_snapshot, public_state
from .catalogue import CONSENT_URL
from .mcp_presentation import options, ASSISTANT


ACTIONS = ('start', 'address-topic', 'tariff-topic', 'promo', 'router-topic', 'housing', 'address', 'needs',
           'tariff', 'router', 'equipment', 'request-code', 'verify-code', 'edit-address')


def form(bundle):
    state, stage = bundle['state'], bundle['state']['stage']
    choices = {'welcome': ['start', 'address-topic', 'tariff-topic', 'promo', 'router-topic'],
               'housing': ['flat', 'house'], 'needs': ['basic', 'family', 'heavy']}
    result = {'stage': stage, 'revision': bundle['revision'], 'instructions': 'Покажите пользователю варианты и уточните недостающие поля. Не выбирайте и не подтверждайте за него.'}
    if stage in choices:
        result['choices'] = choices[stage]
    if stage == 'address' and state.get('address_candidates'):
        result['choices'] = state['address_candidates']
        result['instructions'] = 'В адресе неточность. Покажите кандидатов и запросите точный дом у пользователя, затем action=address с выбранным name. Не выбирайте по сходству самостоятельно.'
    if stage == 'tariff':
        result['choices'] = state.get('offers', [])
    if stage == 'equipment':
        result['choices'] = state.get('equipment_options', []) + [{'key': 'own', 'name': 'Свой роутер'}]
    fields = {'address': {'value': {'type': 'string', 'maxLength': 200, 'title': 'Улица и номер дома'}},
              'router': {'value': {'type': 'string', 'maxLength': 120, 'title': 'Модель роутера'}, 'weak': {'type': 'boolean', 'title': 'Слабый сигнал в комнатах'}},
              'contact': {'channel': {'enum': ['phone', 'email']}, 'value': {'type': 'string', 'title': 'Телефон или email'}},
              'confirm': {'confirmation_code': {'type': 'string', 'pattern': '^[0-9]{6}$'}, 'consent': {'const': True}}}
    if stage in fields:
        result['schema'] = {'type': 'object', 'properties': fields[stage], 'additionalProperties': False}
    if stage == 'contact':
        result['instructions'] += ' request-code запрашивает код, verify-code принимает value=код. SMS только демонстрационные; email отправляется реально при настроенной почте.'
    if stage == 'confirm':
        result['instructions'] = 'Покажите полный итог и согласие по consent_url. После согласия вызовите skaya_application_prepare. Пользователь получит итог и отдельный код на почту владельца MCP. Не угадывайте код; запросите его у пользователя. Затем skaya_application_submit.'
    result['options'] = options(bundle)
    result['display'] = 'Используйте подписи вариантов, не технические значения. Настоящие кнопки — только если клиент их поддерживает; иначе нумерованный список и выбор через skaya_choose.'
    last = next((message for message in reversed(bundle.get('messages', [])) if message['role']=='assistant'), {})
    if last.get('conversational'):
        result['instructions'] = ('Сначала покажите ответ Скаи на вопрос пользователя. Не заменяйте его формой или итогом заявки. '
            'Выбор сохранён; после ответа предложите продолжить текущий шаг. ' + result['instructions'])
    return result


def dialogue(access_id):
    access = active(access_id)
    bundle = public_state(Conversation.objects.get(pk=access.conversation_id))
    return {**bundle, 'assistant': dict(ASSISTANT), 'form': form(bundle)}


def choose(access_id, selection, revision):
    if not isinstance(selection, str) or len(selection) > 300:
        raise InputError('Выберите номер или подпись предложенного варианта.')
    bundle = dialogue(access_id)
    if isinstance(revision, bool) or bundle['revision'] != revision:
        raise InputError('Выбор изменился. Прочитайте варианты заново.', 409)
    selection = selection.strip().casefold()
    matches = [item for item in bundle['form']['options'] if selection in (str(item['number']), item['label'].casefold())]
    if len(matches) != 1:
        raise InputError('Такого варианта сейчас нет. Выберите номер из актуального списка или задайте вопрос Скае.')
    item = matches[0]
    return action(access_id, item['action'], revision, item['value'])


def action(access_id, action, revision, value='', weak=False, channel='phone'):
    if action not in ACTIONS and action != 'text':
        raise InputError('Действие не доступно через MCP.')
    access = active(access_id)
    guard = lambda: active(access_id, lock=True)
    bundle = execute_event(Conversation.objects.get(pk=access.conversation_id), action,
        {'value': value, 'weak': weak, 'channel': channel}, revision,
        lambda purpose, limit: consume(access_id, purpose, limit), guard, channel='mcp')
    return {**bundle, 'assistant': dict(ASSISTANT), 'form': form(bundle)}


def catalogue(access_id):
    active(access_id)
    ensure_catalogue()
    rows, metadata = read_catalogue()
    today = timezone.localdate().isoformat()
    return {'entries': [row for row in rows if not row.get('promo_until') or row['promo_until'] >= today],
            'catalogue': metadata, 'note': 'Ссылки и даты указаны в source/snapshot_date. Статус дома не подтверждает доступность конкретного тарифа.'}


def suggest(access_id, query, housing):
    active(access_id)
    if not isinstance(query, str) or not 3 <= len(query) <= 200:
        raise InputError('Введите адрес от 3 до 200 символов.')
    addresses.refresh()
    return {'items': addresses.suggestions(query, housing)}


def fingerprint(conversation):
    return hashlib.sha256(json.dumps(application_snapshot(conversation.state), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def prepare(access_id, revision):
    consume(access_id, 'confirm-mail', 5)
    with transaction.atomic():
        access = active(access_id, lock=True)
        conversation = Conversation.objects.select_for_update().get(pk=access.conversation_id)
        if conversation.revision != revision:
            raise InputError('Диалог изменился. Прочитайте итог заново.', 409)
        state = conversation.state
        channel = state.get('contact_channel', 'phone')
        if state.get('stage') != 'confirm' or state.get('_verified_' + channel) != state.get(channel) or not state.get(channel):
            raise InputError('Сначала завершите подбор и подтвердите контакт.')
        digest = fingerprint(conversation)
        previous = McpConfirmation.objects.filter(access=access, revision=revision, fingerprint=digest,
            used=False, expires_at__gt=timezone.now()).order_by('-expires_at').first()
        if previous:
            return {'confirmation_id': str(previous.id), 'delivery_status': previous.delivery.status, 'expires_at': previous.expires_at.isoformat(), 'summary': application_snapshot(state)}
        code = str(secrets.randbelow(1000000)).zfill(6)
        delivery = MailDelivery.objects.create(conversation=conversation, kind='mcp_confirm', recipient=access.recipient,
            event_key='mcp-confirm:' + secrets.token_hex(16))
        confirmation = McpConfirmation.objects.create(access=access, revision=revision, fingerprint=digest,
            code_hash=make_password(code), expires_at=timezone.now()+timedelta(minutes=5), delivery=delivery)
        summary = application_snapshot(state)
        transaction.on_commit(lambda: mailing.deliver(delivery.id, {'code': code, 'summary': summary, 'consent_url': CONSENT_URL}))
    delivery.refresh_from_db()
    return {'confirmation_id': str(confirmation.id), 'delivery_status': delivery.status,
            'expires_at': confirmation.expires_at.isoformat(), 'summary': summary,
            'instruction': 'Код отправлен в письме с итогом на почту владельца ключа MCP. Запросите код у пользователя; не сохраняйте заявку до его подтверждения.'}


def submit(access_id, confirmation_id, confirmation_code, consent):
    try:
        uuid.UUID(confirmation_id)
    except (ValueError, TypeError, AttributeError):
        raise InputError('Некорректное подтверждение.')
    if not isinstance(confirmation_code, str) or not re.fullmatch(r'[0-9]{6}', confirmation_code):
        raise InputError('Введите шестизначный код.')
    wrong = False
    with transaction.atomic():
        access = active(access_id, lock=True)
        confirmation = McpConfirmation.objects.select_for_update().filter(pk=confirmation_id, access=access).first()
        if not confirmation:
            raise InputError('Подтверждение не найдено.', 404)
        conversation = Conversation.objects.select_for_update().get(pk=access.conversation_id)
        if confirmation.used:
            if fingerprint(conversation) != confirmation.fingerprint:
                raise InputError('Условия изменились.', 409)
            return dialogue(access_id)
        if consent is not True or confirmation.expires_at <= timezone.now() or confirmation.attempts >= 5:
            raise InputError('Нужно согласие и действующий код подтверждения.')
        if conversation.revision != confirmation.revision or fingerprint(conversation) != confirmation.fingerprint:
            raise InputError('Выбор изменился. Запросите новый код для нового итога.', 409)
        if confirmation.delivery.status not in ('accepted', 'sending', 'unknown'):
            raise InputError('Письмо подтверждения не отправлено.')
        confirmation.attempts += 1
        if not check_password(confirmation_code, confirmation.code_hash):
            confirmation.save(update_fields=['attempts'])
            wrong = True
        else:
            execute_event(conversation, 'application', {'consent': True}, confirmation.revision,
                          lambda purpose, limit: consume(access_id, purpose, limit), lambda: active(access_id, lock=True), channel='mcp')
            confirmation.used = True
            confirmation.code_hash = ''
            confirmation.save(update_fields=['used', 'attempts', 'code_hash'])
    if wrong:
        raise InputError('Неверный код подтверждения.')
    return dialogue(access_id)
