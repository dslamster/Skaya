import json
import os
from io import StringIO
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from django.core.management import call_command
from django.test import Client, TestCase

from .models import Application, Conversation
from . import providers


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', stdout=StringIO())

    def setUp(self):
        self.client = Client(HTTP_HOST='localhost')
        self.bundle = self.client.get('/api/session/').json()

    def event(self, action, data=None, expected=200):
        response = self.client.post('/api/event/', json.dumps({
            'action': action, 'data': data or {}, 'revision': self.bundle['revision']}), content_type='application/json')
        self.assertEqual(response.status_code, expected, response.content)
        if response.status_code == 200:
            self.bundle = response.json()
        return response.json()

    def choose_address(self, address='Есенина улица 1 к 2'):
        self.event('start')
        self.event('housing', {'value': 'flat'})
        self.event('address', {'value': address})

    def contact(self):
        self.choose_address()
        self.event('needs', {'value': 'family'})
        self.event('tariff', {'value': 'want-1000'})
        self.event('router', {'value': 'TP-Link TL-WR841N', 'weak': True})
        self.event('equipment', {'value': 'deco-m4-3'})

    def verify(self):
        result = self.event('request-code', {'value': '+7 900 000 00 00'})
        code = result['messages'][-1]['demo_code']
        self.event('verify-code', {'value': code})

    def test_complete_family_scenario_and_duplicate(self):
        self.contact()
        self.assertEqual(self.bundle['state']['router']['limit'], 100)
        self.assertIn('покрытия', self.bundle['state']['router']['explanation'])
        self.verify()
        self.event('application', {'consent': False}, expected=400)
        self.event('application', {'consent': True})
        self.event('application', {'consent': True})
        self.assertEqual(Application.objects.count(), 1)
        snapshot = Application.objects.get().snapshot
        self.assertEqual(snapshot['tariff']['key'], 'want-1000')
        self.assertEqual(snapshot['equipment']['key'], 'deco-m4-3')
        self.assertEqual(snapshot['mode'], 'demo')

    def test_waiting_unavailable_and_unknown_addresses(self):
        for address, expected in [('Лодейнопольская улица 7', 'waiting'), ('Учебная улица 99', 'unavailable'), ('Неизвестная улица 22', 'unknown')]:
            self.choose_address(address)
            self.assertEqual(self.bundle['state']['address']['status'], expected)
            self.assertEqual(self.bundle['state']['stage'], 'contact')

    def test_unavailable_tariff_is_rejected(self):
        self.choose_address('Муринская дорога 8 к 4')
        self.event('tariff', {'value': 'want-1000'}, expected=400)

    def test_base_tariff_group_has_no_promo(self):
        self.choose_address('Тестовая улица 10')
        self.event('needs', {'value': 'basic'})
        self.assertEqual([item['key'] for item in self.bundle['state']['offers']], ['standard-250'])
        self.event('tariff', {'value': 'want-100'}, expected=400)

    def test_house_has_separate_tariffs(self):
        self.event('start')
        self.event('housing', {'value': 'house'})
        self.event('address', {'value': 'Демо-посёлок, Сосновая улица 1'})
        self.event('needs', {'value': 'family'})
        self.assertEqual(self.bundle['state']['offers'][0]['key'], 'country-pro')

    def test_confirmation_required_and_phone_change_clears_it(self):
        self.choose_address('Лодейнопольская улица 7')
        self.event('application', {'consent': True}, expected=400)
        self.verify()
        conversation = Conversation.objects.get(pk=self.client.session['cid'])
        conversation.state['_sent_at'] = 0
        conversation.save()
        self.event('request-code', {'value': '+7 900 000 00 01'})
        self.assertFalse(self.bundle['state']['verified'])
        self.event('application', {'consent': True}, expected=400)

    def test_wrong_code_attempts_are_saved_and_private_hash_is_hidden(self):
        self.choose_address('Лодейнопольская улица 7')
        self.event('request-code', {'value': '+7 900 000 00 00'})
        self.event('verify-code', {'value': 'not-a-code'})
        self.assertFalse(self.bundle['state']['verified'])
        conversation = Conversation.objects.get(pk=self.client.session['cid'])
        self.assertEqual(conversation.state['_otp_attempts'], 1)
        self.assertNotIn('_otp_hash', self.bundle['state'])

    def test_sessions_are_isolated(self):
        self.choose_address()
        other = Client(HTTP_HOST='localhost').get('/api/session/').json()
        self.assertEqual(other['messages'], [])
        self.assertNotIn('address', other['state'])

    def test_stale_revision_does_not_repeat_action(self):
        old = self.bundle['revision']
        self.event('start')
        response = self.client.post('/api/event/', json.dumps({'action': 'start', 'data': {}, 'revision': old}), content_type='application/json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(response.json()['messages']), len(self.bundle['messages']))

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True, HTTP_HOST='localhost')
        client.get('/api/session/')
        response = client.post('/api/event/', '{}', content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_off_topic_does_not_change_address_step(self):
        self.event('start')
        self.event('housing', {'value': 'flat'})
        self.event('text', {'value': 'Какая погода?'})
        self.assertEqual(self.bundle['state']['stage'], 'address')
        self.assertNotIn('address', self.bundle['state'])


class ProviderTests(TestCase):
    @patch.dict(os.environ, {'CLOUDRU_API_KEY': 'synthetic-cloud', 'OPENAI_API_KEY': 'synthetic-lite'})
    def test_cloud_failure_uses_liteai(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': 'Ответ о тарифе'}}]}).encode()
        with patch('config.providers.urlopen', side_effect=[URLError('timeout'), response]) as send:
            result = providers.answer('Как выбрать тариф?', [])
        self.assertEqual(result['provider'], 'liteai')
        self.assertIn('cloud.ru', send.call_args_list[0].args[0].full_url)
        self.assertIn('liteai.tech', send.call_args_list[1].args[0].full_url)
        self.assertEqual(send.call_count, 2)

    @patch.dict(os.environ, {'CLOUDRU_API_KEY': 'synthetic-cloud', 'OPENAI_API_KEY': 'synthetic-lite'})
    def test_both_failed_are_reported(self):
        with patch('config.providers.urlopen', side_effect=URLError('down')) as send:
            result = providers.answer('Интернет', [])
        self.assertEqual(result['provider'], 'unavailable')
        self.assertEqual(send.call_count, 2)
