"""Single-owner password + email OTP, independent revocable admin sessions."""
import secrets
from datetime import timedelta
from functools import wraps
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.middleware.csrf import rotate_token
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare
from . import mailing
from .models import RateWindow, SkydminAccount, SkydminChallenge, SkydminSession
from .model_keys import audit
from .workflow import InputError

OWNER = 'dslam@mail.ru'
COOKIE = 'skaya_admin'
CHALLENGE_COOKIE = 'skaya_admin_challenge'
COOKIE_PATH = '/api/skydmin/'


def digest(value):
    return salted_hmac('skydmin-secret', value, algorithm='sha256').hexdigest()


def throttle(identity, purpose, limit, seconds=900):
    now = timezone.now()
    key = digest(purpose + ':' + str(int(now.timestamp()) // seconds) + ':' + identity)
    with transaction.atomic():
        RateWindow.objects.get_or_create(key=key, defaults={'expires_at': now + timedelta(seconds=seconds * 2)})
        row = RateWindow.objects.select_for_update().get(pk=key)
        if row.count >= limit:
            raise InputError('Слишком много попыток. Попробуйте позже.', 429)
        row.count += 1
        row.save(update_fields=['count'])


def set_cookie(response, name, value, age):
    response.set_cookie(name, value, max_age=age, path=COOKIE_PATH, secure=not settings.DEBUG, httponly=True, samesite='Strict')


def current_session(request):
    raw = request.COOKIES.get(COOKIE, '')
    if not raw or len(raw) > 100:
        return None
    now = timezone.now()
    session = SkydminSession.objects.filter(pk=digest(raw), expires_at__gt=now, last_seen__gt=now - timedelta(minutes=60)).first()
    if session and session.last_seen < now - timedelta(minutes=2):
        SkydminSession.objects.filter(pk=session.pk).update(last_seen=now)
    return session


def owner_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        session = current_session(request)
        if not session:
            raise InputError('Войдите в панель управления.', 401)
        request.skydmin_session = session
        return view(request, *args, **kwargs)
    return wrapped


def start(request, payload):
    throttle(request.META.get('REMOTE_ADDR', ''), 'login-start', 12)
    email = payload.get('email', '')
    password = payload.get('password', '')
    recovery = payload.get('recovery', False)
    if not isinstance(email, str) or not isinstance(password, str) or len(password) > 256 or not isinstance(recovery, bool):
        raise InputError('Проверьте данные входа.')
    account, _ = SkydminAccount.objects.get_or_create(pk=1)
    allowed = email.strip().casefold() == OWNER
    if not allowed or account.password_hash and not recovery and not check_password(password, account.password_hash):
        # Do not disclose whether an arbitrary email has an account.
        if not allowed:
            check_password(password, make_password(secrets.token_urlsafe(32)))
        raise InputError('Не удалось подтвердить данные входа.', 403)
    if not mailing.enabled():
        raise InputError('Почтовая отправка не настроена. Проверьте SMTP в приватном env.', 503)
    throttle(OWNER, 'login-mail', 8, 3600)
    nonce = secrets.token_urlsafe(32)
    code = str(secrets.randbelow(1000000)).zfill(6)
    purpose = 'setup' if not account.password_hash else 'reset' if recovery else 'login'
    with transaction.atomic():
        locked = SkydminAccount.objects.select_for_update().get(pk=1)
        if locked.password_hash != account.password_hash:
            raise InputError('Настройки входа изменились. Начните вход заново.', 409)
        if SkydminChallenge.objects.filter(created_at__gt=timezone.now() - timedelta(seconds=60)).exists():
            raise InputError('Повторный код можно запросить через минуту.', 429)
        challenge = SkydminChallenge.objects.create(binding_hash=digest(nonce), code_hash=digest(code),
            credential_stamp=digest(account.password_hash), purpose=purpose,
            expires_at=timezone.now() + timedelta(minutes=5), delivery_status='sending')
    # Persist the claim before SMTP; uncertain delivery is never retried automatically.
    try:
        message = EmailMultiAlternatives('Вход в панель Скаи',
            'Код входа в панель Скаи: ' + code + '\nОн действует 5 минут. Если вы не запрашивали вход, проигнорируйте письмо.',
            settings.DEFAULT_FROM_EMAIL, [OWNER])
        message.attach_alternative('<div style="background:#ffffff;color:#24352c;padding:32px;font-family:Arial,sans-serif"><h1>Панель Скаи</h1><p>Код входа</p><p style="font-size:32px;letter-spacing:8px">' + code + '</p><p>Действует 5 минут. Никому не сообщайте код.</p></div>', 'text/html')
        status = 'accepted' if message.send(fail_silently=False) == 1 else 'failed'
    except Exception:
        status = 'unknown'
    SkydminChallenge.objects.filter(pk=challenge.pk).update(delivery_status=status)
    if status != 'accepted':
        raise InputError('Результат отправки кода не подтверждён. Проверьте почту; новый запрос — через минуту.', 503)
    audit('auth.code_sent', purpose)
    return {'challenge': str(challenge.id), 'purpose': purpose, 'expires_in': 300, 'retry_after': 60}, nonce


def verify(request, payload):
    throttle(request.META.get('REMOTE_ADDR', ''), 'login-verify', 20)
    code, password = payload.get('code', ''), payload.get('password', '')
    if not isinstance(code, str) or len(code) != 6 or not code.isdigit() or not isinstance(password, str) or len(password) > 256:
        raise InputError('Введите шестизначный код и корректный пароль.')
    nonce = request.COOKIES.get(CHALLENGE_COOKIE, '')
    error = None
    raw = None
    with transaction.atomic():
        account = SkydminAccount.objects.select_for_update().get(pk=1)
        challenge = SkydminChallenge.objects.select_for_update().filter(pk=payload.get('challenge')).first()
        if not challenge or challenge.used or challenge.delivery_status != 'accepted' or challenge.expires_at <= timezone.now() or challenge.attempts >= 5 or not constant_time_compare(challenge.binding_hash, digest(nonce)) or not constant_time_compare(challenge.credential_stamp, digest(account.password_hash)):
            error = InputError('Код недействителен или истёк. Запросите новый.', 403)
        else:
            challenge.attempts += 1
            challenge.save(update_fields=['attempts'])
            if not constant_time_compare(challenge.code_hash, digest(code)):
                error = InputError('Неверный код.', 403)
            elif challenge.purpose == 'setup' and account.password_hash:
                error = InputError('Пароль уже установлен. Войдите заново.', 409)
            else:
                if challenge.purpose in ('setup', 'reset'):
                    try:
                        validate_password(password)
                    except ValidationError as failure:
                        error = InputError(' '.join(failure.messages))
                    if not error:
                        account.password_hash = make_password(password)
                        account.save()
                        SkydminSession.objects.all().delete()
                if not error:
                    challenge.used = True
                    challenge.save(update_fields=['used'])
                    raw = secrets.token_urlsafe(32)
                    SkydminSession.objects.create(token_hash=digest(raw), expires_at=timezone.now() + timedelta(hours=8), last_seen=timezone.now())
                    audit('auth.login', challenge.purpose)
    if error:
        raise error
    rotate_token(request)
    return raw
