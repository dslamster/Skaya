"""Personal MCP credentials. Raw keys exist only during creation and delivery."""
from datetime import timedelta
import hashlib
import secrets
import time
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from . import mailing, mcp_config
from .models import McpAccess, MailDelivery, RateWindow
from .workflow import InputError


def consume(identity, purpose, limit):
    now = timezone.now()
    key = salted_hmac('skaya-mcp-rate', purpose + now.strftime('%Y-%m-%dT%H') + str(identity)).hexdigest()
    with transaction.atomic():
        RateWindow.objects.get_or_create(key=key, defaults={'expires_at': now + timedelta(hours=2)})
        row = RateWindow.objects.select_for_update().get(pk=key)
        if row.count >= limit:
            raise InputError('Лимит запросов исчерпан. Попробуйте позже.', 429)
        row.count += 1
        row.save(update_fields=['count'])


def active(access_id, lock=False):
    query = McpAccess.objects.select_for_update() if lock else McpAccess.objects
    access = query.filter(pk=access_id, enabled=True, expires_at__gt=timezone.now()).first()
    if not mcp_config.enabled() or not access:
        raise InputError('Доступ MCP истёк или отозван.', 401)
    return access


def authenticate(header):
    if not isinstance(header, str) or len(header) > 160 or not header.startswith('Bearer skaya_mcp_'):
        raise InputError('Нужен личный ключ MCP в Authorization: Bearer.', 401)
    access = McpAccess.objects.filter(key_hash=hashlib.sha256(header[7:].encode()).hexdigest()).first()
    if not access:
        raise InputError('Недействительный ключ MCP.', 401)
    return active(access.id)


def issue(conversation, recipient):
    if not mcp_config.enabled() or not mailing.enabled():
        raise InputError('Отправка доступа пока не настроена. Попробуйте позже.')
    recipient = recipient.strip()
    if len(recipient) > 254:
        raise InputError('Введите email до 254 символов.')
    try:
        validate_email(recipient)
    except ValidationError:
        raise InputError('Введите корректный email.')
    if time.time() - conversation.state.get('_mcp_sent_at', 0) < 60:
        raise InputError('Повторное письмо доступно через минуту.', 429)
    consume(recipient.casefold(), 'access-mail', 3)
    consume(conversation.id, 'access-mail', 3)
    raw = 'skaya_mcp_' + secrets.token_urlsafe(32)
    delivery = MailDelivery.objects.create(conversation=conversation, kind='mcp_access', recipient=recipient,
        event_key='mcp-access:' + secrets.token_hex(16))
    access = McpAccess.objects.create(conversation=conversation, recipient=recipient,
        key_hash=hashlib.sha256(raw.encode()).hexdigest(), expires_at=timezone.now() + timedelta(days=mcp_config.token_days()), delivery=delivery)
    conversation.state['_mcp_sent_at'] = time.time()
    context = {'endpoint': mcp_config.PUBLIC_URL, 'mcp_key': raw,
               'expires_at': timezone.localtime(access.expires_at).strftime('%d.%m.%Y %H:%M')}
    def send():
        mailing.deliver(delivery.id, context)
        if MailDelivery.objects.get(pk=delivery.id).status == 'failed':
            McpAccess.objects.filter(pk=access.id).update(enabled=False)
    transaction.on_commit(send)
