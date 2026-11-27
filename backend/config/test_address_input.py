from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase, override_settings
from . import addresses, mcp_tools
from .models import Conversation, DemoAddress
from .services import execute_event
from .test_data_sync import directory
from .test_address_fixture import install_test_directory


@override_settings(SKAYA_CATALOGUE_AUTO_REFRESH=False, SKAYA_ADDRESS_LIVE_ENABLED=True)
class AddressInputTests(TestCase):
    def setUp(self):
        call_command('seed_demo', stdout=StringIO())
        install_test_directory()

    def test_layout_and_mixed_input_use_exact_existing_house(self):
        for text in ['tctybyf ekbwf 1 r 2', '  TCTYBYF   EKBWF 1 R 2  ', 'Есенина ekbwf 1 r 2']:
            result, candidates = addresses.interpret(text, 'flat')
            self.assertEqual(result['name'], 'Есенина улица 1 к 2')
            self.assertEqual(result['source'], 'official')
            self.assertIn('input_correction', result)
            self.assertEqual(candidates, [])

    def test_typo_suggests_but_never_assigns_house_or_status(self):
        result, candidates = addresses.interpret('Есенена улица 1 к 2', 'flat')
        self.assertEqual(result['source'], 'unknown')
        self.assertIn('Есенина улица 1 к 2', [item['name'] for item in candidates])
        self.assertEqual(addresses.suggestions('Есенена 999 к 2', 'flat'), [])

    def test_ambiguous_candidates_require_selection_and_mcp_exposes_them(self):
        install_test_directory(extra=True)
        conversation = Conversation.objects.create(state={'housing':'flat','stage':'address'})
        bundle = execute_event(conversation, 'address', {'value':'Есеннина 1 к 2'}, 0, lambda *_: None)
        self.assertEqual(bundle['state']['stage'], 'address')
        self.assertNotIn('address', bundle['state'])
        candidates = bundle['state']['address_candidates']
        self.assertGreaterEqual(len(candidates), 2)
        self.assertEqual(mcp_tools.form(bundle)['choices'], candidates)
        conversation.refresh_from_db()
        result = execute_event(conversation, 'address', {'value':'Есенина улица 1 к 2'}, bundle['revision'], lambda *_: None)
        self.assertEqual(result['state']['address']['name'], 'Есенина улица 1 к 2')
        self.assertNotIn('address_candidates', result['state'])

    def test_invalid_input_keeps_address_form_without_false_status(self):
        for value in ['123456', '!!!', 'abc', 'Есенина']:
            conversation = Conversation.objects.create(state={'housing':'flat','stage':'address'})
            bundle = execute_event(conversation, 'address', {'value':value}, 0, lambda *_: None)
            self.assertEqual(bundle['state']['stage'], 'address')
            self.assertNotIn('address', bundle['state'])

    @override_settings(SKAYA_ADDRESS_LIVE_ENABLED=True)
    def test_official_cache_and_status_survive_layout_repair(self):
        addresses.install(directory())
        with patch('config.addresses.fetch_directory') as fetch:
            result, candidates = addresses.interpret('hecfyjdcrfz ekbwf 14', 'flat')
        self.assertEqual(result['source'], 'official')
        self.assertEqual(result['status'], 'waiting')
        self.assertFalse(candidates)
        fetch.assert_not_called()

    def test_layout_is_handled_without_model_in_free_text(self):
        conversation = Conversation.objects.create(state={'housing':'flat','stage':'address'})
        with patch('config.services.providers.answer') as answer:
            bundle = execute_event(conversation,'text',{'value':'tctybyf ekbwf 1 r 2'},0,lambda *_:None)
        answer.assert_not_called()
        self.assertEqual(bundle['state']['stage'], 'needs')
        self.assertIn('Распознала адрес', bundle['messages'][-1]['text'])

    def test_street_without_house_is_a_clarification_not_a_model_request(self):
        conversation = Conversation.objects.create(state={'housing':'flat','stage':'address'})
        with patch('config.services.providers.answer') as answer:
            bundle = execute_event(conversation,'text',{'value':'tctybyf'},0,lambda *_:None)
        answer.assert_not_called()
        self.assertEqual(bundle['state']['stage'], 'address')
        self.assertTrue(bundle['state']['address_candidates'])
