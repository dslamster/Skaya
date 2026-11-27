import json
from pathlib import Path
from django.core.management import BaseCommand, CommandError
from config.addresses import refresh, install
from config.models import AddressCache


class Command(BaseCommand):
    help = 'Read-only refresh of the public directory used by the official form.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true')
        parser.add_argument('--file', help='Explicit local official JSON for initial import; never a URL')

    def handle(self, *args, **options):
        if options['file']:
            install(json.loads(Path(options['file']).read_text(encoding='utf-8')))
        else:
            refresh(force=options['force'])
        row = AddressCache.objects.filter(pk=1).first()
        if not row or row.status != 'ready':
            raise CommandError('Directory refresh failed; previous data retained.')
        self.stdout.write(f'Official directory: {len(row.payload["homes"])} street groups; checked {row.checked_at.isoformat()}')
