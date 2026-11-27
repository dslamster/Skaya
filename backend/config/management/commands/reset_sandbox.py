from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command


class Command(BaseCommand):
    help = 'Clear only the explicitly isolated local Skaya sandbox.'

    def handle(self, *args, **options):
        database = settings.DATABASES['default']
        if not (settings.DEBUG
                and database['NAME'] == 'skaya_sandbox'
                and database['HOST'] == '127.0.0.1'
                and str(database['PORT']) == '3317'):
            raise CommandError('Reset allowed only for DEBUG sandbox at 127.0.0.1:3317/skaya_sandbox')
        call_command('flush', interactive=False, verbosity=0)
        self.stdout.write(self.style.SUCCESS('Local sandbox cleared; migrations preserved.'))
