"""Checks on the disposable local sandbox only, including a real failed connection."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client, override_settings

db = settings.DATABASES['default']
if not (settings.DEBUG and db['NAME'] == 'skaya_sandbox' and str(db['PORT']) == '3317' and db['HOST'] == '127.0.0.1'):
    raise SystemExit('Only isolated local sandbox is allowed')
client = Client(HTTP_HOST='localhost')
assert client.get('/api/health/').json() == {'status': 'ok'}
assert client.post('/api/health/').status_code == 405
with override_settings(DEBUG=False):
    try:
        call_command('reset_sandbox')
    except CommandError:
        pass
    else:
        raise AssertionError('Production reset must be rejected')
with connection.cursor() as cursor:
    cursor.execute('SELECT COUNT(*) FROM django_migrations')
    migration_count = cursor.fetchone()[0]
ContentType.objects.get_or_create(app_label='sandbox_check', model='disposable_marker')
call_command('reset_sandbox')
assert not ContentType.objects.filter(app_label='sandbox_check').exists()
with connection.cursor() as cursor:
    cursor.execute('SELECT COUNT(*) FROM django_migrations')
    assert cursor.fetchone()[0] == migration_count
old_port = connection.settings_dict['PORT']
connection.close()
try:
    connection.settings_dict['PORT'] = '1'
    with override_settings(DEBUG=False):
        response = client.get('/api/health/')
    assert response.status_code == 503
    assert response.json() == {'status': 'unavailable'}
finally:
    connection.close()
    connection.settings_dict['PORT'] = old_port
assert client.get('/api/health/').json() == {'status': 'ok'}
print('PASS: real DB, actual connection failure, recovery, safe reset and production reset refusal')
