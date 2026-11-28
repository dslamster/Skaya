from datetime import timedelta
from io import StringIO
import hashlib
import json
from unittest.mock import patch
from django.core import mail
from django.core.management import call_command
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone
from .models import Conversation, McpAccess, MailDelivery, McpConfirmation, Application
from . import mcp_tools
from .services import execute_event
from .test_address_fixture import install_test_directory


@override_settings(DEBUG=True, SKAYA_CATALOGUE_AUTO_REFRESH=False, SKAYA_ADDRESS_LIVE_ENABLED=True,
    SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', SKAYA_MANAGER_EMAIL='manager@example.test')
class McpTests(TransactionTestCase):
    def setUp(self):
        call_command('seed_demo', stdout=StringIO())
        install_test_directory()
        self.client = Client(HTTP_HOST='localhost')
        self.conversation = Conversation.objects.create()
        delivery = MailDelivery.objects.create(conversation=self.conversation, kind='mcp_access', recipient='owner@example.test', event_key='fixture')
        self.raw = 'skaya_mcp_' + 'synthetic-local-key-not-real-123456789'
        self.access = McpAccess.objects.create(conversation=self.conversation, recipient='owner@example.test',
            key_hash=hashlib.sha256(self.raw.encode()).hexdigest(), expires_at=timezone.now()+timedelta(days=1), delivery=delivery)

    def rpc(self, method, params=None, **headers):
        payload = {'jsonrpc':'2.0','id':1,'method':method}
        if params is not None:
            payload['params'] = params
        return self.client.post('/mcp', json.dumps(payload), content_type='application/json',
            HTTP_AUTHORIZATION='Bearer '+self.raw, HTTP_ACCEPT='application/json, text/event-stream', **headers)

    def test_official_sdk_initialize_list_and_call(self):
        response = self.rpc('initialize', {'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['result']['serverInfo']['name'], 'Ская')
        tools = self.rpc('tools/list').json()['result']['tools']
        self.assertIn('skaya_action', [tool['name'] for tool in tools])
        result = self.rpc('tools/call', {'name':'skaya_dialogue_get','arguments':{}}).json()['result']
        self.assertFalse(result.get('isError', False), result)
        self.assertIn('welcome', json.dumps(result))

    def test_auth_origin_revocation_expiry_and_query_secrets(self):
        self.assertEqual(self.client.post('/mcp', '{}', content_type='application/json').status_code, 401)
        self.assertEqual(self.rpc('tools/list', HTTP_ORIGIN='https://evil.example').status_code, 403)
        self.assertEqual(self.client.post('/mcp?key=no', '{}', content_type='application/json').status_code, 400)
        self.access.enabled = False
        self.access.save()
        self.assertEqual(self.rpc('tools/list').status_code, 401)
        self.access.enabled, self.access.expires_at = True, timezone.now()-timedelta(seconds=1)
        self.access.save()
        self.assertEqual(self.rpc('tools/list').status_code, 401)

    def test_access_email_has_key_but_database_and_public_result_do_not(self):
        result = execute_event(self.conversation, 'mcp-access', {'value':'recipient@example.test'}, 0, lambda *_: None)
        message = mail.outbox[-1]
        self.assertIn('skaya_mcp_', message.body)
        self.assertNotIn('skaya_mcp_', json.dumps(result))
        created = McpAccess.objects.get(recipient='recipient@example.test')
        self.assertNotIn('skaya_mcp_', created.key_hash)
        self.assertIn('https://skynet.dwashaga.ru/mcp', message.body)

    def test_foreign_dialogue_cannot_be_selected_by_tool_argument(self):
        foreign = Conversation.objects.create(messages=[{'role':'assistant','text':'private-foreign-content'}])
        result = self.rpc('tools/call', {'name':'skaya_dialogue_get','arguments':{'conversation_id':str(foreign.id)}})
        self.assertNotIn('private-foreign-content', result.content.decode())
        result = mcp_tools.action(self.access.id, 'start', 0)
        self.assertEqual(result['state']['stage'], 'housing')
        foreign.refresh_from_db()
        self.assertEqual(foreign.revision, 0)

    def ready(self):
        actions = [('start',''),('housing','flat'),('address','Есенина улица 1 к 2'),('needs','basic'),('tariff','want-100'),('router','Cudy WR3000'),('equipment','own'),('request-code','+7 900 000 00 00')]
        revision = 0
        for action, value in actions:
            result = mcp_tools.action(self.access.id, action, revision, value)
            revision = result['revision']
        code = result['messages'][-1]['demo_code']
        return mcp_tools.action(self.access.id,'verify-code',revision,code)

    def test_application_needs_payload_bound_email_code_and_is_idempotent(self):
        ready = self.ready()
        with patch('config.mcp_tools.secrets.randbelow', return_value=123456):
            prepared = mcp_tools.prepare(self.access.id, ready['revision'])
        self.assertNotIn('123456', json.dumps(prepared))
        self.assertIn('123456', mail.outbox[-1].body)
        before = len(mail.outbox)
        self.assertEqual(mcp_tools.prepare(self.access.id, ready['revision'])['confirmation_id'], prepared['confirmation_id'])
        self.assertEqual(len(mail.outbox), before)
        from .workflow import InputError
        with self.assertRaises(InputError):
            mcp_tools.submit(self.access.id, prepared['confirmation_id'], '000000', True)
        self.assertEqual(McpConfirmation.objects.get().attempts, 1)
        with self.assertRaises(InputError):
            mcp_tools.action(self.access.id,'application',ready['revision'])
        result = mcp_tools.submit(self.access.id, prepared['confirmation_id'], '123456', True)
        self.assertEqual(result['state']['stage'], 'done')
        before = len(mail.outbox)
        repeated = mcp_tools.submit(self.access.id, prepared['confirmation_id'], '123456', True)
        self.assertEqual(repeated['state']['application_id'], result['state']['application_id'])
        self.assertEqual(Application.objects.count(), 1)
        self.assertEqual(len(mail.outbox), before)

    def test_changed_selection_invalidates_confirmation(self):
        ready = self.ready()
        prepared = mcp_tools.prepare(self.access.id, ready['revision'])
        mcp_tools.action(self.access.id,'edit-address',ready['revision'])
        from .workflow import InputError
        with self.assertRaises(InputError):
            mcp_tools.submit(self.access.id,prepared['confirmation_id'],'123456',True)
        self.assertEqual(Application.objects.count(), 0)

    def test_strict_types_and_bad_confirmation_do_not_change_state(self):
        result = self.rpc('tools/call', {'name':'skaya_action', 'arguments':{'action':'start', 'revision': True}}).json()['result']
        self.assertTrue(result['isError'])
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.revision, 0)
        result = self.rpc('tools/call', {'name':'skaya_application_submit', 'arguments':{'confirmation_id':'invalid', 'confirmation_code':'123456', 'consent':True}}).json()['result']
        self.assertTrue(result['isError'])
        self.assertEqual(Application.objects.count(), 0)

    def test_rate_limit_and_http_boundaries(self):
        from .mcp_access import consume
        from .workflow import InputError
        consume(self.access.id, 'fixture-rate', 1)
        with self.assertRaises(InputError):
            consume(self.access.id, 'fixture-rate', 1)
        self.assertEqual(self.client.get('/mcp', HTTP_AUTHORIZATION='Bearer '+self.raw).status_code, 405)
        self.assertEqual(self.client.post('/mcp', '{}', content_type='text/plain', HTTP_AUTHORIZATION='Bearer '+self.raw).status_code, 415)
        self.assertEqual(self.client.post('/mcp', 'x'*16001, content_type='application/json', HTTP_AUTHORIZATION='Bearer '+self.raw).status_code, 413)

    def test_quick_start_prompt_and_human_readable_choices(self):
        listed = self.rpc('prompts/list').json()['result']
        self.assertIn('skaya', [item['name'] for item in listed['prompts']])
        prompt = self.rpc('prompts/get', {'name':'skaya'}).json()['result']
        self.assertIn('skaya_dialogue_get', prompt['messages'][0]['content']['text'])
        result = self.rpc('tools/call', {'name':'skaya_dialogue_get','arguments':{}}).json()['result']
        text = result['content'][0]['text']
        self.assertTrue(text.startswith('Ская: Привет'))
        self.assertIn('1. Подключить интернет', text)
        for technical in ('revision', 'flat', 'house', '"state"', 'skaya_action'):
            self.assertNotIn(technical, text)
        self.assertEqual(result['structuredContent']['revision'], 0)
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.revision, 0)

    def test_number_and_label_selection_use_current_server_options(self):
        from .workflow import InputError
        state = mcp_tools.choose(self.access.id, '1', 0)
        self.assertEqual(state['state']['stage'], 'housing')
        with self.assertRaises(InputError):
            mcp_tools.choose(self.access.id,'2',0)
        state = mcp_tools.choose(self.access.id,'Частный дом',state['revision'])
        self.assertEqual(state['state']['housing'],'house')
        self.assertEqual(state['state']['stage'],'address')
        with self.assertRaises(InputError):
            mcp_tools.choose(self.access.id, 'application', state['revision'])
        self.assertEqual(Application.objects.count(), 0)

    def test_conversational_identity_is_preserved_in_readable_reply(self):
        result = self.rpc('tools/call', {'name':'skaya_message', 'arguments':{'text':'Кто ты?', 'revision':0}}).json()['result']
        self.assertFalse(result.get('isError', False))
        self.assertIn('виртуальный помощник Ская', result['content'][0]['text'])

    def test_company_is_explicit_in_continued_mcp_conversation_at_confirmation(self):
        from copy import deepcopy
        self.ready()
        self.conversation.refresh_from_db()
        original=deepcopy(self.conversation.state)
        self.assertEqual(original['stage'],'confirm')
        info=self.rpc('initialize',{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}}).json()['result']
        self.assertEqual(info['serverInfo']['version'],'1.2.0')
        self.assertIn('из какой ты компании',info['instructions'])
        for question in ('Из какой ты компании?', 'Кого представляешь?', 'Что за компания у вас?'):
            with self.subTest(question=question), patch('config.providers.answer') as answer:
                response=self.rpc('tools/call',{'name':'skaya_message','arguments':{'text':question,'revision':self.conversation.revision}}).json()['result']
                self.assertFalse(response.get('isError',False),response)
                self.assertIn('виртуальный помощник компании SkyNet',response['content'][0]['text'])
                self.assertNotIn('Проверьте ваш выбор:',response['content'][0]['text'])
                self.assertEqual(response['structuredContent']['assistant']['company'],'SkyNet')
                self.assertIn('Сначала покажите ответ Скаи',response['structuredContent']['form']['instructions'])
                self.conversation.refresh_from_db()
                self.assertEqual(self.conversation.state,original)
                answer.assert_not_called()
        self.assertFalse(Application.objects.filter(conversation=self.conversation).exists())

    def test_numbered_options_cannot_bypass_application_confirmation(self):
        ready = self.ready()
        from .workflow import InputError
        self.assertEqual(mcp_tools.form(ready)['options'], [])
        with self.assertRaises(InputError):
            mcp_tools.choose(self.access.id,'1',ready['revision'])
        self.assertEqual(Application.objects.count(), 0)
