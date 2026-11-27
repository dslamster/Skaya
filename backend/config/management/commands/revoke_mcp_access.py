from django.core.management.base import BaseCommand, CommandError
from config.models import McpAccess
import uuid


class Command(BaseCommand):
    help = 'Revoke a personal MCP access by its database UUID; never pass the raw key.'

    def add_arguments(self, parser):
        parser.add_argument('access_id')

    def handle(self, access_id, **options):
        try:
            identity = uuid.UUID(access_id)
        except ValueError:
            raise CommandError('Expected access UUID, not a key.')
        if not McpAccess.objects.filter(pk=identity).update(enabled=False):
            raise CommandError('Access not found.')
        self.stdout.write('MCP access revoked.')
