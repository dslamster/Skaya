"""Bounded SMTP, private delivery records and no automatic resend after uncertainty."""
from email.mime.image import MIMEImage
from pathlib import Path
import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from .models import MailDelivery


def enabled():
    return bool(settings.SKAYA_EMAIL_ENABLED and settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL)


def deliver(delivery_id, context):
    if not enabled():
        MailDelivery.objects.filter(pk=delivery_id, status='pending').update(status='failed', updated_at=timezone.now())
        return
    # Atomic claim prevents duplicate sends. No OTP or rendered body is stored.
    if not MailDelivery.objects.filter(pk=delivery_id, status='pending').update(status='sending', updated_at=timezone.now()):
        return
    row = MailDelivery.objects.get(pk=delivery_id)
    try:
        context = {**context, 'kind': row.kind}
        subject = {'code': 'Код подтверждения — Ская', 'manager': 'Новая тестовая заявка — Ская',
                   'mcp_access': 'Ваш доступ к Скае по MCP', 'mcp_confirm': 'Подтверждение выбранного комплекта — Ская'}.get(row.kind, 'Ваш комплект интернета — Ская помогла с выбором')
        message = EmailMultiAlternatives(subject, render_to_string('mail/message.txt', context),
            settings.DEFAULT_FROM_EMAIL, [row.recipient], headers={'Message-ID': f'<{row.id}@skynet.dwashaga.ru>'})
        message.attach_alternative(render_to_string('mail/message.html', context), 'text/html')
        message.mixed_subtype = 'related'
        image = MIMEImage((Path(__file__).parent / 'assets/skaya-mail.png').read_bytes(), _subtype='png')
        image.add_header('Content-ID', '<skaya-mascot>')
        image.add_header('Content-Disposition', 'inline', filename='skaya.png')
        message.attach(image)
        status = 'accepted' if message.send(fail_silently=False) == 1 else 'failed'
    except smtplib.SMTPResponseException:
        status = 'failed'
    except Exception:
        # SMTP may have accepted DATA before a timeout. Never claim delivery or retry blindly.
        status = 'unknown'
    MailDelivery.objects.filter(pk=row.pk).update(status=status, updated_at=timezone.now())


def statuses(conversation):
    return {row.kind: row.status for row in MailDelivery.objects.filter(conversation=conversation).order_by('created_at')}
