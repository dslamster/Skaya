import uuid
from django.db import models


class CatalogueEntry(models.Model):
    key = models.SlugField(primary_key=True)
    data = models.JSONField()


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
