import json
import os
from io import StringIO
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.core import mail

from .models import Application, Conversation, MailDelivery, CatalogueEntry
from . import providers
from .test_address_fixture import install_test_directory


@override_settings(SKAYA_CATALOGUE_AUTO_REFRESH=False, SKAYA_ADDRESS_LIVE_ENABLED=True)
class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', stdout=StringIO())
        install_test_directory()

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
        changed = CatalogueEntry.objects.get(pk='want-1000')
        changed.data['price'] += 100
        changed.save()
        self.event('application', {'consent': True})
        self.assertEqual(Application.objects.count(), 1)
        snapshot = Application.objects.get().snapshot
        self.assertEqual(snapshot['tariff']['key'], 'want-1000')
        self.assertEqual(snapshot['equipment']['key'], 'deco-m4-3')
        self.assertEqual(snapshot['mode'], 'demo')

    def test_waiting_unavailable_and_unknown_addresses(self):
        for address, expected in [('Лодейнопольская улица 7', 'waiting'), ('Учебная улица 99', 'unknown'), ('Неизвестная улица 22', 'unknown')]:
            self.choose_address(address)
            self.assertEqual(self.bundle['state']['address']['status'], expected)
            self.assertEqual(self.bundle['state']['stage'], 'contact')

    def test_unavailable_tariff_is_rejected(self):
        self.choose_address('Муринская дорога 8 к 4')
        self.event('tariff', {'value': 'nonexistent-tariff'}, expected=400)

    def test_connected_address_uses_preliminary_offers(self):
        self.choose_address('Есенина улица 1 к 2')
        self.event('needs', {'value': 'basic'})
        self.assertTrue(self.bundle['state']['offers'])
        self.assertEqual(self.bundle['state']['address']['tariff_eligibility'], 'unverified')

    def test_house_has_separate_tariffs(self):
        self.event('start')
        self.event('housing', {'value': 'house'})
        self.event('address', {'value': 'Сосновая улица 1'})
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

    @patch('config.api.providers.answer')
    def test_greeting_and_identity_do_not_need_model(self, answer):
        self.event('text', {'value': 'привет'})
        self.assertIn('Здравствуйте', self.bundle['messages'][-1]['text'])
        self.assertTrue(self.bundle['messages'][-1]['conversational'])
        for question in ('Кто ты?', 'Ты кто?', 'Расскажи о себе'):
            self.event('text', {'value': question})
            self.assertIn('виртуальный помощник Ская', self.bundle['messages'][-1]['text'])
        self.assertEqual(self.bundle['state']['stage'], 'welcome')
        answer.assert_not_called()

    def test_social_messages_never_become_address_needs_or_router(self):
        self.event('start')
        self.event('housing', {'value': 'flat'})
        self.event('text', {'value': 'привет'})
        self.assertNotIn('address', self.bundle['state'])
        self.event('text', {'value': 'Есенина улица 1 к 2'})
        self.assertEqual(self.bundle['state']['stage'], 'needs')
        self.event('text', {'value': 'спасибо'})
        self.assertEqual(self.bundle['state']['stage'], 'needs')
        self.event('text', {'value': 'Нас 4 человека, фильмы и игры'})
        self.assertEqual(self.bundle['state']['stage'], 'tariff')
        self.event('tariff', {'value': 'want-1000'})
        self.event('text', {'value': 'Кто ты'})
        self.assertEqual(self.bundle['state']['stage'], 'router')
        self.assertNotIn('router', self.bundle['state'])
        self.event('text', {'value': 'TP-Link TL-WR841N'})
        self.assertEqual(self.bundle['state']['router']['limit'], 100)

    @patch('config.api.providers.answer', return_value={'text': 'Да, это одно устройство.', 'provider': 'cloudru'})
    def test_question_preserves_selection_and_passes_safe_context(self, answer):
        self.contact()
        conversation = Conversation.objects.get(pk=self.client.session['cid'])
        conversation.state['phone'] = '79001112233'
        conversation.state['email'] = 'private@example.test'
        conversation.state['_code'] = 'private-hash'
        conversation.save()
        before = self.client.get('/api/session/').json()['state']
        self.event('text', {'value': 'маршрутизатор — это роутер и есть?'})
        self.assertEqual(self.bundle['state'], before)
        self.assertTrue(self.bundle['messages'][-1]['conversational'])
        context = answer.call_args.args[2]
        self.assertEqual(context['tariff']['key'], 'want-1000')
        self.assertEqual(context['equipment']['key'], 'deco-m4-3')
        serialized = json.dumps(context, ensure_ascii=False)
        for private in ('Есенина', '79001112233', 'private@example.test', 'private-hash'):
            self.assertNotIn(private, serialized)

    @patch('config.api.providers.answer', return_value={'text': 'Уточним, что важно.', 'provider': 'cloudru'})
    def test_clarification_without_question_mark_does_not_advance_needs(self, answer):
        self.choose_address()
        self.event('text', {'value': 'не понимаю разницу'})
        self.assertEqual(self.bundle['state']['stage'], 'needs')
        answer.assert_called_once()

    @patch.dict(os.environ, {'CLOUDRU_API_KEY': '', 'OPENAI_API_KEY': ''})
    def test_knowledge_fallback_answers_instead_of_only_menu(self):
        self.event('text', {'value': 'маршрутизатор это роутер?'})
        self.assertIn('названия одного устройства', self.bundle['messages'][-1]['text'])
        self.event('text', {'value': 'Дорогой роутер для плотных стен'})
        self.assertIn('сама по себе этого не гарантирует', self.bundle['messages'][-1]['text'])
        self.assertNotIn('генераци', self.bundle['messages'][-1]['text'])

    @patch('config.api.providers.answer')
    def test_thinking_reply_keeps_current_step_without_model(self, answer):
        self.event('start')
        for question in ('еще думаю', 'ещё подумаю', 'пока не решила'):
            self.event('text', {'value': question})
            self.assertIn('не торопитесь', self.bundle['messages'][-1]['text'])
            self.assertEqual(self.bundle['state']['stage'], 'housing')
        answer.assert_not_called()


    @override_settings(SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test',
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', SKAYA_MANAGER_EMAIL='manager@example.test')
    def test_email_code_receipt_manager_and_duplicate(self):
        self.contact()
        with patch('config.workflow.secrets.randbelow', return_value=123456), self.captureOnCommitCallbacks(execute=True):
            result = self.event('request-code', {'value': 'visitor@example.test', 'channel': 'email'})
        self.assertNotIn('123456', json.dumps(result))
        self.assertNotIn('demo_code', result['messages'][-1])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('123456', mail.outbox[0].body)
        self.assertEqual(MailDelivery.objects.get().status, 'accepted')
        self.event('verify-code', {'value': '123456'})
        self.assertTrue(self.bundle['state']['verified'])
        self.event('verify-code', {'value': '123456'}, expected=400)
        with self.captureOnCommitCallbacks(execute=True):
            self.event('application', {'consent': True})
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(mail.outbox[1].to, ['visitor@example.test'])
        self.assertEqual(mail.outbox[2].to, ['manager@example.test'])
        self.assertIn('Есенина', mail.outbox[1].body)
        self.assertIn('TP-Link Deco M4', mail.outbox[1].body)
        self.assertIn('С выбором помогла Ская', mail.outbox[1].body)
        self.assertIn('cid:skaya-mascot', mail.outbox[1].alternatives[0].content)
        self.assertEqual(Application.objects.get().snapshot['email'], 'visitor@example.test')
        with self.captureOnCommitCallbacks(execute=True):
            self.event('application', {'consent': True})
        self.assertEqual(len(mail.outbox), 3)

    @override_settings(SKAYA_EMAIL_ENABLED=False)
    def test_email_disabled_is_not_reported_as_sent(self):
        self.contact()
        self.event('request-code', {'value': 'visitor@example.test', 'channel': 'email'}, expected=400)
        self.assertEqual(MailDelivery.objects.count(), 0)

    @override_settings(SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test')
    def test_smtp_timeout_is_unknown_without_retry_or_code_leak(self):
        self.contact()
        with patch('config.mailing.EmailMultiAlternatives.send', side_effect=TimeoutError('private smtp secret')) as send:
            with self.captureOnCommitCallbacks(execute=True):
                self.event('request-code', {'value': 'visitor@example.test', 'channel': 'email'})
            delivery = MailDelivery.objects.get()
            from .mailing import deliver
            deliver(delivery.id, {'code': '000000'})
            self.assertEqual(send.call_count, 1)
        result = self.client.get('/api/session/').json()
        self.assertEqual(result['mail_status']['code'], 'unknown')
        self.assertNotIn('private smtp secret', json.dumps(result))
        self.event('request-code', {'value': 'other@example.test', 'channel': 'email'}, expected=429)

    @override_settings(SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test')
    def test_email_recipient_validation_and_failed_send(self):
        import smtplib
        self.contact()
        self.event('request-code', {'value': 'bad\r\nBcc: victim@example.test', 'channel': 'email'}, expected=400)
        with patch('config.workflow.secrets.randbelow', return_value=123456), patch('config.mailing.EmailMultiAlternatives.send', side_effect=smtplib.SMTPDataError(550, b'rejected')), self.captureOnCommitCallbacks(execute=True):
            self.event('request-code', {'value': 'visitor@example.test', 'channel': 'email'})
        self.assertEqual(MailDelivery.objects.get().status, 'failed')
        self.event('verify-code', {'value': '123456'}, expected=400)


    @override_settings(SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test',
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', SKAYA_MANAGER_EMAIL='manager@example.test')
    def test_manager_failure_does_not_undo_saved_application(self):
        import smtplib
        self.contact()
        with patch('config.workflow.secrets.randbelow', return_value=123456), self.captureOnCommitCallbacks(execute=True):
            self.event('request-code', {'value': 'visitor@example.test', 'channel': 'email'})
        self.event('verify-code', {'value': '123456'})
        with patch('config.mailing.EmailMultiAlternatives.send', side_effect=[1, smtplib.SMTPDataError(550, b'rejected')]), self.captureOnCommitCallbacks(execute=True):
            self.event('application', {'consent': True})
        self.assertEqual(Application.objects.count(), 1)
        statuses = self.client.get('/api/session/').json()['mail_status']
        self.assertEqual(statuses['receipt'], 'accepted')
        self.assertEqual(statuses['manager'], 'failed')

    @override_settings(SKAYA_EMAIL_ENABLED=False)
    def test_disabled_mail_never_sends_pending_delivery(self):
        from .mailing import deliver
        row = MailDelivery.objects.create(conversation=Conversation.objects.get(), recipient='visitor@example.test', event_key='unit:disabled', kind='code')
        with patch('config.mailing.EmailMultiAlternatives.send') as send:
            deliver(row.id, {'code': '123456'})
        send.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.status, 'failed')

    @override_settings(SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test', SKAYA_MANAGER_EMAIL='invalid-manager')
    def test_invalid_manager_does_not_prevent_saving(self):
        self.contact()
        self.verify()
        with patch('config.mailing.EmailMultiAlternatives.send') as send:
            with self.captureOnCommitCallbacks(execute=True):
                self.event('application', {'consent': True})
        send.assert_not_called()
        self.assertEqual(Application.objects.count(), 1)
        self.assertEqual(MailDelivery.objects.get(kind='manager').status, 'failed')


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
        self.assertNotIn('генераци', result['text'])
        self.assertEqual(send.call_count, 2)
