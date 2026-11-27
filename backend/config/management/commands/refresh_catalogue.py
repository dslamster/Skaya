from django.core.management import BaseCommand, CommandError
from config.catalogue_sync import ensure_catalogue, info


class Command(BaseCommand):
    help = 'Refresh the reviewed official catalogue once per day; --force explicitly retries now.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true')

    def handle(self, *args, **options):
        ensure_catalogue(force=options['force'])
        result = info()
        self.stdout.write(str(result))
        if result['status'] == 'failed':
            raise CommandError('Refresh failed; last successful snapshot retained. See config_cataloguesnapshot.error.')
