from django.core.management import BaseCommand
from django.db import transaction
from config.catalogue import ADDRESSES, EQUIPMENT, TARIFFS
from config.models import CatalogueEntry, DemoAddress
import json
from pathlib import Path


class Command(BaseCommand):
    help = 'Publish the reviewed tariff snapshot and clearly marked demo addresses.'

    @transaction.atomic
    def handle(self, *args, **options):
        for item in TARIFFS + EQUIPMENT:
            CatalogueEntry.objects.get_or_create(key=item['key'], defaults={'data': item})
        team = json.loads((Path(__file__).resolve().parents[2] / 'data/demo-addresses.json').read_text(encoding='utf-8'))
        for item in ADDRESSES + team:
            DemoAddress.objects.update_or_create(name=item['name'], defaults={key: value for key, value in item.items() if key != 'name'})
        self.stdout.write('Snapshot and demo addresses published; no conversations or applications changed.')
