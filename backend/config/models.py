import uuid
from django.db import models


class CatalogueEntry(models.Model):
    key = models.SlugField(primary_key=True)
    data = models.JSONField()


class CatalogueSnapshot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16)
    entries = models.JSONField(default=list)
    sources = models.JSONField(default=list)
    warnings = models.JSONField(default=list)
    error = models.CharField(max_length=300, blank=True)


class CatalogueState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    snapshot = models.ForeignKey(CatalogueSnapshot, null=True, on_delete=models.PROTECT)
    last_attempt_date = models.DateField(null=True)
    status = models.CharField(max_length=16, default='seed')
    attempt_id = models.UUIDField(null=True)


class AddressCache(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    payload = models.JSONField(default=dict)
    checksum = models.CharField(max_length=64, blank=True)
    checked_at = models.DateTimeField(null=True)
    last_attempt_date = models.DateField(null=True)
    status = models.CharField(max_length=16, default='empty')


class DemoAddress(models.Model):
    name = models.CharField(max_length=200, unique=True, db_collation='utf8mb4_unicode_ci')
    housing = models.CharField(max_length=12)
    status = models.CharField(max_length=20)
    tariff_keys = models.JSONField(default=list)


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    state = models.JSONField(default=dict)
    messages = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class Application(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.OneToOneField(Conversation, on_delete=models.CASCADE)
    fingerprint = models.CharField(max_length=64)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class RateWindow(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField()


class MailDelivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_key = models.CharField(max_length=100, unique=True)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12)
    recipient = models.EmailField()
    status = models.CharField(max_length=12, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class McpAccess(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    recipient = models.EmailField()
    key_hash = models.CharField(max_length=64, unique=True)
    enabled = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    delivery = models.OneToOneField(MailDelivery, on_delete=models.PROTECT)


class McpConfirmation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    access = models.ForeignKey(McpAccess, on_delete=models.CASCADE)
    revision = models.PositiveIntegerField()
    fingerprint = models.CharField(max_length=64)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)
    delivery = models.OneToOneField(MailDelivery, on_delete=models.PROTECT)
