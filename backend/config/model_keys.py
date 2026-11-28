"""Server-only key registry. Never serialize ciphertext or decrypted credentials."""
import os
from decimal import Decimal, InvalidOperation
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import ModelKey, SkayaPolicy, SkydminAudit
from .workflow import InputError

PROVIDERS = {
    'cloudru': {'name': 'Cloud.ru', 'base': 'https://foundation-models.api.cloud.ru/v1', 'env': 'CLOUDRU_API_KEY', 'model_env': 'CLOUDRU_MODEL', 'model': 'GigaChat/GigaChat-4-708B-A41'},
    'liteai': {'name': 'LiteAI', 'base': 'https://api.liteai.tech/v1', 'env': 'OPENAI_API_KEY', 'model_env': 'LITEAI_MODEL', 'model': 'claude-sonnet-4-6'},
}
MAX_ACTIVE = 4


def audit(action, target='', **details):
    SkydminAudit.objects.create(action=action, target=str(target)[:100], details=details)


def ensure_policy():
    existing = SkayaPolicy.objects.filter(pk=1, initialized=True).first()
    if existing:
        return existing
    with transaction.atomic():
        SkayaPolicy.objects.get_or_create(pk=1)
        policy = SkayaPolicy.objects.select_for_update().get(pk=1)
        if not policy.initialized:
            for position, (provider, info) in enumerate(PROVIDERS.items()):
                value = os.environ.get(info['env'], '').strip()
                if value and not value.startswith('REPLACE_'):
                    ModelKey.objects.create(label=info['name'] + ' · env', provider=provider,
                        model=os.environ.get(info['model_env'], info['model']), secret_env=info['env'], position=position)
            policy.initialized = True
            policy.save(update_fields=['initialized'])
    return policy


def cipher():
    try:
        return Fernet(settings.SKAYA_KEYS_ENCRYPTION_KEY.encode('ascii'))
    except (ValueError, TypeError, UnicodeError):
        raise InputError('Для добавления ключей настройте SKAYA_KEYS_ENCRYPTION_KEY в приватном env.', 503)


def encryption_ready():
    try:
        cipher()
        return True
    except InputError:
        return False


def secret_for(key):
    if key.secret_env:
        expected = PROVIDERS.get(key.provider, {}).get('env')
        value = os.environ.get(expected, '').strip() if key.secret_env == expected else ''
        return value if value and not value.startswith('REPLACE_') else ''
    try:
        return cipher().decrypt(key.secret_ciphertext.encode('ascii')).decode('utf-8') if key.secret_ciphertext else ''
    except (InvalidToken, InputError, UnicodeError):
        return ''


def public_key(key):
    return {name: getattr(key, name) for name in ('id', 'label', 'provider', 'model', 'enabled', 'position', 'input_price', 'output_price', 'currency')} | {
        'configured': bool(secret_for(key)), 'source': 'env' if key.secret_env else 'encrypted',
    }


def parse_price(value):
    if value is None or value == '':
        return None
    try:
        price = Decimal(str(value))
        if not price.is_finite() or not 0 <= price <= 100000000 or price.as_tuple().exponent < -6:
            raise ValueError()
        return price
    except (ValueError, InvalidOperation):
        raise InputError('Цена должна быть от 0 до 100000000, до 6 знаков после запятой.')


def save_key(payload, key_id=None):
    if set(payload) - {'label', 'provider', 'model', 'secret', 'enabled', 'input_price', 'output_price', 'currency'}:
        raise InputError('Некорректные поля ключа.')
    ensure_policy()
    with transaction.atomic():
        SkayaPolicy.objects.select_for_update().get(pk=1)
        if key_id:
            key = ModelKey.objects.filter(pk=key_id, deleted_at=None).first()
            if not key:
                raise InputError('Ключ не найден.', 404)
        else:
            key = ModelKey(position=ModelKey.objects.count())
        for field in ('label', 'model', 'provider', 'currency'):
            if field in payload:
                value = payload[field]
                if not isinstance(value, str) or not value.strip() or len(value) > {'label': 100, 'model': 160, 'provider': 16, 'currency': 3}[field] or any(ord(c) < 32 for c in value):
                    raise InputError('Проверьте название, провайдера и модель.')
                setattr(key, field, value.strip())
        if not key.label or not key.model or key.provider not in PROVIDERS or key.currency not in ('RUB', 'USD'):
            raise InputError('Укажите название, модель, провайдера и валюту RUB или USD.')
        if key_id and payload.get('provider', key.provider) != ModelKey.objects.get(pk=key_id).provider:
            raise InputError('Для другого провайдера создайте новый ключ.')
        for field in ('input_price', 'output_price'):
            if field in payload:
                setattr(key, field, parse_price(payload[field]))
        if 'enabled' in payload:
            if not isinstance(payload['enabled'], bool):
                raise InputError('Некорректное состояние ключа.')
            key.enabled = payload['enabled']
        value = payload.get('secret', '')
        if not isinstance(value, str) or len(value) > 8192:
            raise InputError('Проверьте API-ключ.')
        if value:
            value = value.strip()
            if len(value) < 8 or any(c.isspace() for c in value):
                raise InputError('API-ключ не должен содержать пробелы и переносы.')
            for other in ModelKey.objects.filter(provider=key.provider, deleted_at=None).exclude(pk=key.pk):
                if secret_for(other) == value:
                    raise InputError('Этот ключ уже добавлен.')
            key.secret_ciphertext = cipher().encrypt(value.encode()).decode('ascii')
            key.secret_env = ''
        if not key.secret_env and not key.secret_ciphertext:
            raise InputError('Введите API-ключ.')
        others = list(ModelKey.objects.filter(enabled=True, deleted_at=None).exclude(pk=key.pk))
        if key.enabled and not secret_for(key):
            raise InputError('Ключ не настроен или не расшифровывается. Проверьте приватный env.')
        if key.enabled and len(others) >= MAX_ACTIVE:
            raise InputError('Одновременно можно включить до четырёх ключей.')
        if not key.enabled and not any(secret_for(item) for item in others):
            raise InputError('Нужен хотя бы один настроенный активный ключ.')
        key.save()
        audit('key.updated' if key_id else 'key.created', key.id, enabled=key.enabled, provider=key.provider)
    return key


def delete_key(key_id):
    ensure_policy()
    with transaction.atomic():
        SkayaPolicy.objects.select_for_update().get(pk=1)
        key = ModelKey.objects.filter(pk=key_id, deleted_at=None).first()
        if not key:
            raise InputError('Ключ не найден.', 404)
        if not any(secret_for(item) for item in ModelKey.objects.filter(enabled=True, deleted_at=None).exclude(pk=key.id)):
            raise InputError('Последний настроенный активный ключ удалить нельзя.')
        key.secret_ciphertext = key.secret_env = ''
        key.enabled = False
        key.deleted_at = timezone.now()
        key.save()
        audit('key.deleted', key.id)


def reorder(ids):
    ensure_policy()
    if not isinstance(ids, list) or len(ids) != len(set(ids)) or any(not isinstance(value, str) for value in ids):
        raise InputError('Проверьте порядок ключей.')
    with transaction.atomic():
        SkayaPolicy.objects.select_for_update().get(pk=1)
        keys = list(ModelKey.objects.filter(deleted_at=None))
        if set(ids) != {str(key.id) for key in keys}:
            raise InputError('Список изменился. Обновите ключи.', 409)
        for key in keys:
            key.position = ids.index(str(key.id))
        ModelKey.objects.bulk_update(keys, ['position'])
        audit('key.reordered', 'chain', order=ids)
