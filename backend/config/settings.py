import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
env_name = os.environ.get('SKAYA_ENV_FILE', '')
if env_name:
    env_path = Path(env_name)
    if not env_path.is_absolute() or not env_path.is_file():
        raise ImproperlyConfigured('SKAYA_ENV_FILE must point to an existing absolute file')
    public_path = BASE_DIR.parent / 'public'
    if env_path.resolve().is_relative_to(public_path.resolve()):
        raise ImproperlyConfigured('Private environment file must be outside public')
    load_dotenv(env_path, override=False)
DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'
if not DEBUG and not env_name:
    raise ImproperlyConfigured('SKAYA_ENV_FILE is required outside local debug mode')
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('DJANGO_SECRET_KEY must be configured')
    SECRET_KEY = 'local-sandbox-only'
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith('REPLACE_')):
    raise ImproperlyConfigured('Configure a random DJANGO_SECRET_KEY of at least 50 characters')
if not DEBUG and any(not os.environ.get(name, '').strip()
                     or os.environ[name].startswith('REPLACE_')
                     for name in ('DB_NAME', 'DB_USER', 'DB_PASSWORD')):
    raise ImproperlyConfigured('Production database credentials must be configured')
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
INSTALLED_APPS = ['django.contrib.contenttypes', 'config']
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'APP_DIRS': True}]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
SESSION_ENGINE = 'django.contrib.sessions.backends.signed_cookies'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 86400
# Owner primary prompt + addition (including JSON Unicode escapes). Other
# endpoints enforce their smaller per-route limits before decoding payloads.
DATA_UPLOAD_MAX_MEMORY_SIZE = 110000
SKAYA_SMS_MODE = 'demo'
SKAYA_CATALOGUE_AUTO_REFRESH = os.environ.get('SKAYA_CATALOGUE_AUTO_REFRESH', 'true').lower() in ('1', 'true')
SKAYA_ADDRESS_LIVE_ENABLED = os.environ.get('SKAYA_ADDRESS_LIVE_ENABLED', 'true').lower() in ('1', 'true')
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
if os.environ.get('MAIL_MAILER', 'smtp') not in ('', 'smtp'):
    raise ImproperlyConfigured('MAIL_MAILER must be smtp')
EMAIL_HOST = os.environ.get('MAIL_HOST') or os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('MAIL_PORT') or os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('MAIL_USERNAME') or os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('MAIL_PASSWORD') or os.environ.get('EMAIL_HOST_PASSWORD', '')
mail_scheme = os.environ.get('MAIL_SCHEME', '').lower()
EMAIL_USE_SSL = mail_scheme in ('smtps', 'ssl') or os.environ.get('EMAIL_USE_SSL', '0').lower() in ('1', 'true')
EMAIL_USE_TLS = mail_scheme in ('tls', 'starttls') or (not EMAIL_USE_SSL and os.environ.get('EMAIL_USE_TLS', '1').lower() in ('1', 'true'))
EMAIL_TIMEOUT = min(10, max(1, int(os.environ.get('MAIL_TIMEOUT') or '8')))
from email.utils import formataddr
mail_from_address = os.environ.get('MAIL_FROM_ADDRESS') or os.environ.get('DEFAULT_FROM_EMAIL', '')
DEFAULT_FROM_EMAIL = formataddr((os.environ.get('MAIL_FROM_NAME') or 'Ская · На одной волне', mail_from_address)) if mail_from_address else ''
SKAYA_EMAIL_ENABLED = (os.environ.get('SKY_ACCOUNT_MAIL_ENABLED') or os.environ.get('SKAYA_EMAIL_ENABLED', '0')).lower() in ('1', 'true')
SKAYA_MANAGER_EMAIL = os.environ.get('MAIL_MANAGER_ADDRESS', '')
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured('Choose either EMAIL_USE_TLS or EMAIL_USE_SSL')
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.mysql',
    'NAME': os.environ.get('DB_NAME', 'skaya_sandbox'),
    'USER': os.environ.get('DB_USER', 'skaya'),
    'PASSWORD': os.environ.get('DB_PASSWORD', ''),
    'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
    'PORT': os.environ.get('DB_PORT', '3306'),
    'TEST': {'CHARSET': 'utf8mb4', 'COLLATION': 'utf8mb4_unicode_ci'},
    'OPTIONS': {
        'charset': 'utf8mb4',
        'connect_timeout': 5,
        'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
    },
}}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True
TIME_ZONE = 'Europe/Moscow'
LANGUAGE_CODE = 'ru'
SKAYA_KEYS_ENCRYPTION_KEY = os.environ.get('SKAYA_KEYS_ENCRYPTION_KEY', '')
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
CSRF_TRUSTED_ORIGINS = ['https://skynet.dwashaga.ru']
if DEBUG:
    CSRF_TRUSTED_ORIGINS += ['http://127.0.0.1:5173', 'http://localhost:5173', 'http://127.0.0.1:4173', 'http://127.0.0.1:4191']
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_SSL_REDIRECT = os.environ.get('DJANGO_SECURE_SSL_REDIRECT', '0') == '1'
# Enable redirect only after HTTPS forwarding on the hosting account is verified.
if os.environ.get('DJANGO_TRUST_PROXY_HTTPS', '0') == '1':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
