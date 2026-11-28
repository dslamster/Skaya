"""Isolated UI review only: real Django/MySQL/SMTP, synthetic model responses.

Never imported by production. Does not use or overwrite the normal sandbox.
"""
import json
import os
from pathlib import Path
import secrets
import sys
from datetime import timedelta
from unittest.mock import MagicMock, patch
import MySQLdb
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent
private = ROOT / 'local-data/skydmin-review.env'
if not private.exists():
    private.write_text('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(48) + '\nSKAYA_KEYS_ENCRYPTION_KEY=' + Fernet.generate_key().decode() + '\n', encoding='utf-8')
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings', DJANGO_DEBUG='1',
    SKAYA_ENV_FILE=str(private), DB_NAME='skaya_admin_review', DB_USER='root', DB_HOST='127.0.0.1', DB_PORT='3317', DB_PASSWORD='',
    SKY_ACCOUNT_MAIL_ENABLED='true', MAIL_HOST='127.0.0.1', MAIL_PORT='1025', MAIL_SCHEME='', EMAIL_USE_TLS='0',
    MAIL_USERNAME='', MAIL_PASSWORD='', MAIL_FROM_ADDRESS='skaya@review.example.test', MAIL_MANAGER_ADDRESS='manager@review.example.test',
    SKAYA_CATALOGUE_AUTO_REFRESH='false', SKAYA_ADDRESS_LIVE_ENABLED='false',
    CLOUDRU_API_KEY='synthetic-cloud-review-only', OPENAI_API_KEY='synthetic-lite-review-only')
sys.path.insert(0, str(ROOT / 'backend'))
with MySQLdb.connect(host='127.0.0.1', port=3317, user='root') as db:
    with db.cursor() as cursor:
        cursor.execute('CREATE DATABASE IF NOT EXISTS skaya_admin_review CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
import django
django.setup()
from django.core.management import call_command
from django.utils import timezone
from config.models import Conversation, ModelKey, ModelUsage
from config.model_keys import ensure_policy
call_command('migrate', verbosity=0, interactive=False)
ensure_policy()
ModelKey.objects.update(input_price=10, output_price=20)
if not Conversation.objects.exists():
    for index, (text, stage) in enumerate([
        ('Хочу подключить интернет для семьи. Вечером смотрим фильмы и работаем из дома.', 'router'),
        ('Подойдёт ли мой роутер для скорости 500 Мбит?', 'equipment'),
        ('Помогите выбрать тариф для видеозвонков', 'tariff'),
        ('Можно продолжить позже? Пока сравниваю варианты.', 'needs'),
    ]):
        row = Conversation.objects.create(revision=3, state={'stage':stage, 'housing':'flat'}, messages=[
            {'role':'user','text':text,'at':timezone.now().isoformat()},
            {'role':'assistant','text':'Помогу подобрать подходящий вариант. Сколько устройств будет одновременно в сети?','at':timezone.now().isoformat()},
            {'role':'user','text':'Два ноутбука и телевизор. Хочу подключить интернет','at':timezone.now().isoformat()}],
            last_activity_at=timezone.now()-timedelta(minutes=index*3))
        key = ModelKey.objects.order_by('position')[index % 2]
        ModelUsage.objects.create(key=key, key_label=key.label, provider=key.provider, model=key.model,
            conversation=row, status='success', input_tokens=1200+index*100, output_tokens=180,
            input_price=10, output_price=20, currency='RUB', cost='.0156', latency_ms=540)

def response(*args, **kwargs):
    request = args[0]
    payload = json.loads(request.data)
    analysis = 'Ты аналитик' in payload['messages'][0]['content']
    text = json.dumps({'summary':'Посетитель выбирает интернет для семьи: два ноутбука и телевизор. Нужно уточнить адрес и возможности роутера.',
        'prospect_level':'high','evidence':'Хочу подключить интернет',
        'failure_reason':'Диалог продолжается; отказ не зафиксирован.', 'next_action':'Проверить адрес и подобрать тариф.'}, ensure_ascii=False) if analysis else 'Для двух ноутбуков и телевизора подберём скорость под ваши задачи. Уточним адрес и возможности роутера.'
    value = MagicMock()
    value.__enter__.return_value.read.return_value = json.dumps({'choices':[{'message':{'content':text},'finish_reason':'stop'}],
        'usage':{'prompt_tokens':1300,'completion_tokens':170}}).encode()
    return value

print('ISOLATED REVIEW: synthetic model adapter, local SMTP sink; no external calls', flush=True)
with patch('config.providers.urlopen', side_effect=response):
    call_command('runserver','127.0.0.1:8001',use_reloader=False)
