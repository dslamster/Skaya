"""Run the normal local sandbox with a private env and local-only mailbox defaults."""
import os
from pathlib import Path
import secrets
import sys
from cryptography.fernet import Fernet

root = Path(__file__).resolve().parent.parent
private = root / 'local-data/skaya-local.env'
private.parent.mkdir(parents=True,exist_ok=True)
if not private.exists():
    private.write_text('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(48) + '\nSKAYA_KEYS_ENCRYPTION_KEY=' + Fernet.generate_key().decode() + '\n'
        'SKY_ACCOUNT_MAIL_ENABLED=true\nMAIL_MAILER=smtp\nMAIL_SCHEME=\nMAIL_HOST=127.0.0.1\nMAIL_PORT=1025\nEMAIL_USE_TLS=0\n'
        'MAIL_FROM_ADDRESS=skaya@local.example.test\nMAIL_MANAGER_ADDRESS=manager@local.example.test\n'
        'CLOUDRU_API_KEY=\nOPENAI_API_KEY=\n', encoding='utf-8')
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings',DJANGO_DEBUG='1',SKAYA_ENV_FILE=str(private),
    DB_HOST='127.0.0.1',DB_PORT='3317',DB_USER='root',DB_PASSWORD='',DB_NAME='skaya_sandbox')
sys.path.insert(0,str(root/'backend'))
import django
django.setup()
from django.core.management import call_command
call_command('migrate',interactive=False)
call_command('runserver','127.0.0.1:8000',use_reloader=False)
