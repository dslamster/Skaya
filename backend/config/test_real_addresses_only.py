from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase, override_settings
from . import addresses, mcp_tools
from .models import AddressCache, Conversation
from .services import execute_event
from .test_data_sync import directory
from .workflow import public_state


@override_settings(SKAYA_CATALOGUE_AUTO_REFRESH=False, SKAYA_ADDRESS_LIVE_ENABLED=True)
class RealAddressOnlyTests(TestCase):
    def setUp(self):
        call_command('seed_demo', stdout=StringIO())
        addresses.install(directory())

    def test_official_directory_layout_and_suggestions(self):
        result, candidates = addresses.interpret('hecfyjdcrfz ekbwf 14', 'flat')
        self.assertEqual((result['source'], result['status']), ('official', 'waiting'))
        self.assertEqual(candidates, [])
        self.assertTrue(all(row['source'] == 'official' for row in addresses.suggestions('Русановская 15', 'flat')))

    def test_no_demo_even_if_official_unavailable(self):
        AddressCache.objects.all().delete()
        with patch('config.addresses.fetch_directory', side_effect=TimeoutError()):
            self.assertEqual(addresses.check('Альпийский пер., 16', 'flat')['status'], 'unknown')
            self.assertEqual(addresses.suggestions('Альпийский 16', 'flat'), [])

    def test_old_demo_state_is_not_shown_or_used_for_choices(self):
        conversation = Conversation.objects.create(state={'housing':'flat', 'stage':'needs', 'address':{'source':'demo','status':'connected','name':'Учебная 99','tariff_keys':['want-100']}})
        visible = public_state(conversation)
        self.assertEqual(visible['state']['stage'], 'address')
        self.assertNotIn('address', visible['state'])
        self.assertEqual(visible['addresses'], [])
        self.assertEqual(mcp_tools.form(visible)['stage'], 'address')
        updated = execute_event(conversation, 'needs', {'value':'basic'}, 0, lambda *_: None)
        self.assertEqual(updated['state']['stage'], 'address')
        self.assertNotIn('address', updated['state'])

    def test_expired_snapshot_preserves_official_status_and_is_marked_stale(self):
        row = AddressCache.objects.get(pk=1)
        row.status = 'failed'
        row.save(update_fields=['status'])
        result = addresses.check('Русановская улица 14', 'flat')
        self.assertEqual((result['source'], result['status'], result['stale']), ('official', 'waiting', True))
