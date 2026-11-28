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
    last_activity_at = models.DateTimeField(null=True, db_index=True)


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


class SkayaPolicy(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    initialized = models.BooleanField(default=False)
    mcp_enabled = models.BooleanField(default=True)
    mcp_token_days = models.PositiveSmallIntegerField(default=7)


class ModelKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=100)
    provider = models.CharField(max_length=16)
    model = models.CharField(max_length=160)
    secret_env = models.CharField(max_length=40, blank=True)
    secret_ciphertext = models.TextField(blank=True)
    enabled = models.BooleanField(default=True)
    position = models.PositiveIntegerField(default=0)
    input_price = models.DecimalField(max_digits=16, decimal_places=6, null=True)
    output_price = models.DecimalField(max_digits=16, decimal_places=6, null=True)
    currency = models.CharField(max_length=3, default='RUB')
    deleted_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ModelUsage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    key = models.ForeignKey(ModelKey, null=True, on_delete=models.SET_NULL)
    key_label = models.CharField(max_length=100)
    provider = models.CharField(max_length=16)
    model = models.CharField(max_length=160)
    conversation = models.ForeignKey(Conversation, null=True, on_delete=models.SET_NULL)
    purpose = models.CharField(max_length=16, default='dialogue')
    instructions_revision = models.PositiveIntegerField(null=True)
    status = models.CharField(max_length=20, default='pending')
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    input_price = models.DecimalField(max_digits=16, decimal_places=6, null=True)
    output_price = models.DecimalField(max_digits=16, decimal_places=6, null=True)
    cost = models.DecimalField(max_digits=24, decimal_places=12, null=True)
    currency = models.CharField(max_length=3)
    latency_ms = models.PositiveIntegerField(null=True)
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class ConversationEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    action = models.CharField(max_length=32)
    channel = models.CharField(max_length=8, default='web')
    stage_before = models.CharField(max_length=24, blank=True)
    stage_after = models.CharField(max_length=24, blank=True)
    outcome = models.CharField(max_length=16, default='ok')
    created_at = models.DateTimeField(auto_now_add=True)


class ConversationAnalysis(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    revision = models.PositiveIntegerField()
    status = models.CharField(max_length=16, default='pending')
    data = models.JSONField(default=dict)
    source = models.CharField(max_length=16, default='events')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['conversation', 'revision'], name='unique_analysis_revision')]


class SkydminAccount(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    password_hash = models.CharField(max_length=128, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class SkydminChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    binding_hash = models.CharField(max_length=64)
    code_hash = models.CharField(max_length=64)
    credential_stamp = models.CharField(max_length=64)
    purpose = models.CharField(max_length=12)
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)
    delivery_status = models.CharField(max_length=12, default='pending')
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class SkydminSession(models.Model):
    token_hash = models.CharField(primary_key=True, max_length=64)
    expires_at = models.DateTimeField()
    last_seen = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class SkydminAudit(models.Model):
    action = models.CharField(max_length=40)
    target = models.CharField(max_length=100, blank=True)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class AssistantPromptSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    draft_text = models.TextField(blank=True)
    draft_enabled = models.BooleanField(default=True)
    draft_primary_mode = models.CharField(max_length=10, default='reference')
    draft_primary_text = models.TextField(blank=True)
    draft_version = models.PositiveIntegerField(default=0)
    active_revision = models.PositiveIntegerField(default=0)


class AssistantInstructionVersion(models.Model):
    revision = models.PositiveIntegerField(unique=True)
    text = models.TextField(blank=True)
    enabled = models.BooleanField(default=True)
    primary_mode = models.CharField(max_length=10, default='reference')
    primary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
