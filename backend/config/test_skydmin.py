import json
import os
import re
import secrets
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from cryptography.fernet import Fernet
from django.core import mail
from django.test import TestCase, TransactionTestCase, Client, override_settings
from django.utils import timezone
from . import skydmin_auth as auth, model_keys, providers
from .models import (Conversation, ConversationAnalysis, ModelKey, ModelUsage, SkayaPolicy,
    SkydminAccount, SkydminChallenge, SkydminSession, RateWindow, McpAccess, MailDelivery)

SETTINGS = dict(SKAYA_CATALOGUE_AUTO_REFRESH=False, SKAYA_ADDRESS_LIVE_ENABLED=False,
    SKAYA_EMAIL_ENABLED=True, EMAIL_HOST='localhost', DEFAULT_FROM_EMAIL='skaya@example.test',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    SKAYA_KEYS_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
ENV = {'CLOUDRU_API_KEY': 'synthetic-cloud-admin', 'OPENAI_API_KEY': 'synthetic-lite-admin'}
PASSWORD = 'Skaya-local-test-4821!'


def fake_response(text='Готово', usage=True):
    response = MagicMock()
    data = {'choices': [{'message': {'content': text}, 'finish_reason': 'stop'}]}
    if usage:
        data['usage'] = {'prompt_tokens': 100, 'completion_tokens': 50}
    response.__enter__.return_value.read.return_value = json.dumps(data).encode()
    return response


@override_settings(**SETTINGS)
class SkydminAuthTests(TestCase):
    def setUp(self):
        self.client = Client(HTTP_HOST='localhost')

    def post(self, path, data, client=None):
        return (client or self.client).post('/api/skydmin/'+path, json.dumps(data), content_type='application/json')

    def start(self, password='', recovery=False):
        SkydminChallenge.objects.update(created_at=timezone.now()-timedelta(minutes=2))
        response = self.post('login/start/', {'email': auth.OWNER, 'password': password, 'recovery': recovery})
        self.assertEqual(response.status_code, 200, response.content)
        code = re.search(r'\b\d{6}\b', mail.outbox[-1].body).group()
        return response.json()['challenge'], code

    def setup_owner(self):
        challenge, code = self.start()
        response = self.post('login/verify/', {'challenge': challenge, 'code': code, 'password': PASSWORD})
        self.assertEqual(response.status_code, 200, response.content)
        return challenge, code

    def test_first_login_password_and_one_use_mail_code(self):
        challenge, code = self.setup_owner()
        account = SkydminAccount.objects.get(pk=1)
        self.assertNotEqual(account.password_hash, PASSWORD)
        self.assertNotIn(code, SkydminChallenge.objects.get(pk=challenge).code_hash)
        self.assertTrue(self.client.get('/api/skydmin/session/').json()['authenticated'])
        self.assertEqual(self.post('login/verify/', {'challenge': challenge, 'code': code, 'password': PASSWORD}).status_code, 403)
        raw = self.client.cookies[auth.COOKIE].value
        self.assertFalse(SkydminSession.objects.filter(pk=raw).exists())
        self.assertTrue(self.client.cookies[auth.COOKIE]['httponly'])
        self.assertEqual(self.client.cookies[auth.COOKIE]['samesite'], 'Strict')

    def test_only_owner_and_password_required_on_subsequent_login(self):
        self.assertEqual(self.post('login/start/', {'email':'someone@example.test'}).status_code, 403)
        self.assertFalse(getattr(mail, 'outbox', []))
        self.setup_owner()
        old_count = len(mail.outbox)
        self.assertEqual(self.post('login/start/', {'email':auth.OWNER,'password':'incorrect'}).status_code, 403)
        self.assertEqual(len(mail.outbox), old_count)
        challenge, code = self.start(PASSWORD)
        self.assertEqual(SkydminChallenge.objects.get(pk=challenge).purpose, 'login')
        self.assertEqual(self.post('login/verify/', {'challenge':challenge,'code':code}).status_code, 200)

    def test_wrong_browser_expiry_attempts_and_cooldown(self):
        challenge, code = self.start()
        other = Client(HTTP_HOST='localhost')
        body = {'challenge':challenge,'code':code,'password':PASSWORD}
        self.assertEqual(self.post('login/verify/', body, other).status_code, 403)
        for _ in range(5):
            self.assertEqual(self.post('login/verify/', {**body,'code': '111111' if code!='111111' else '222222'}).status_code,403)
        self.assertEqual(self.post('login/verify/', body).status_code,403)
        challenge, code = self.start()
        SkydminChallenge.objects.filter(pk=challenge).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.post('login/verify/', {'challenge':challenge,'code':code,'password':PASSWORD}).status_code,403)
        SkydminChallenge.objects.update(created_at=timezone.now()-timedelta(minutes=2))
        self.assertEqual(self.post('login/start/', {'email':auth.OWNER}).status_code,200)  # previous creation was moved to the past
        self.assertEqual(self.post('login/start/', {'email':auth.OWNER}).status_code,429)

    def test_logout_revokes_replayed_cookie_and_idle_session(self):
        self.setup_owner()
        cookie = self.client.cookies[auth.COOKIE].value
        self.assertEqual(self.post('logout/',{}).status_code,200)
        self.client.cookies[auth.COOKIE] = cookie
        self.assertEqual(self.client.get('/api/skydmin/keys/').status_code,401)
        SkydminSession.objects.create(token_hash=auth.digest(cookie),expires_at=timezone.now()+timedelta(hours=1),last_seen=timezone.now()-timedelta(minutes=61))
        self.assertEqual(self.client.get('/api/skydmin/keys/').status_code,401)

    def test_recovery_revokes_sessions_and_earlier_login_challenge(self):
        self.setup_owner()
        old_cookie = self.client.cookies[auth.COOKIE].value
        old_challenge, old_code = self.start(PASSWORD)
        old_nonce = self.client.cookies[auth.CHALLENGE_COOKIE].value
        challenge, code = self.start(recovery=True)
        new_password = 'A-new-password-for-Skaya-921!'
        self.assertEqual(self.post('login/verify/', {'challenge':challenge,'code':code,'password':new_password}).status_code,200)
        other = Client(HTTP_HOST='localhost'); other.cookies[auth.COOKIE]=old_cookie
        self.assertEqual(other.get('/api/skydmin/keys/').status_code,401)
        self.client.cookies[auth.CHALLENGE_COOKIE]=old_nonce
        self.assertEqual(self.post('login/verify/', {'challenge':old_challenge,'code':old_code}).status_code,403)

    def test_admin_auth_requires_csrf_even_before_login(self):
        client = Client(HTTP_HOST='localhost', enforce_csrf_checks=True)
        client.get('/api/skydmin/session/')
        self.assertEqual(self.post('login/start/', {'email':auth.OWNER},client).status_code,403)
        csrf = client.cookies['csrftoken'].value
        response = client.post('/api/skydmin/login/start/',json.dumps({'email':auth.OWNER}), content_type='application/json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code,200,response.content)


@override_settings(**SETTINGS)
@patch.dict(os.environ, ENV)
class SkydminManagementTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ENV))
        self.client=Client(HTTP_HOST='localhost')
        token=secrets.token_urlsafe(32)
        SkydminSession.objects.create(token_hash=auth.digest(token),expires_at=timezone.now()+timedelta(hours=1),last_seen=timezone.now())
        self.client.cookies[auth.COOKIE]=token
        model_keys.ensure_policy()

    def post(self,path,data):
        return self.client.post('/api/skydmin/'+path,json.dumps(data),content_type='application/json')

    def test_every_private_resource_requires_admin_not_public_conversation(self):
        outsider=Client(HTTP_HOST='localhost')
        session=outsider.session;session['email']=auth.OWNER;session['is_admin']=True;session.save()
        row=Conversation.objects.create()
        for path in ['keys/','billing/','conversations/',f'conversations/{row.id}/','mcp/','audit/']:
            self.assertEqual(outsider.get('/api/skydmin/'+path).status_code,401,path)

    def test_ciphertext_and_secret_never_leave_server(self):
        key='synthetic-secret-new-73019'
        response=self.post('keys/',{'label':'Резерв','provider':'liteai','model':'claude-sonnet-4-6','secret':key,'enabled':False})
        self.assertEqual(response.status_code,200,response.content)
        row=ModelKey.objects.get(label='Резерв')
        self.assertNotIn(key,row.secret_ciphertext)
        self.assertEqual(model_keys.secret_for(row),key)
        data=self.client.get('/api/skydmin/keys/').content.decode()
        self.assertNotIn(key,data);self.assertNotIn(row.secret_ciphertext,data)
        self.assertNotIn('synthetic-cloud-admin',data)
        with override_settings(SKAYA_KEYS_ENCRYPTION_KEY=Fernet.generate_key().decode()):
            self.assertEqual(model_keys.secret_for(row),'')

    def test_last_active_key_cannot_be_disabled_deleted_or_emptied(self):
        keys=list(ModelKey.objects.order_by('position'))
        self.assertEqual(self.post(f'keys/{keys[0].id}/',{'enabled':False}).status_code,200)
        self.assertEqual(self.post(f'keys/{keys[1].id}/',{'enabled':False}).status_code,400)
        self.assertEqual(self.client.delete(f'/api/skydmin/keys/{keys[1].id}/').status_code,400)
        self.assertEqual(self.client.delete(f'/api/skydmin/keys/{keys[0].id}/').status_code,200)
        self.assertEqual(ModelKey.objects.filter(enabled=True,deleted_at=None).count(),1)
        model_keys.ensure_policy()
        self.assertEqual(ModelKey.objects.filter(deleted_at=None).count(),1)

    def test_reorder_changes_fallback_and_billing_counts_both_attempts(self):
        keys=list(ModelKey.objects.order_by('position'))
        ids=[str(keys[1].id),str(keys[0].id)]
        self.assertEqual(self.post('keys/order/',{'ids':ids}).status_code,200)
        for key in keys:
            self.assertEqual(self.post(f'keys/{key.id}/',{'input_price':'10','output_price':'20'}).status_code,200)
        with patch('config.providers.urlopen',side_effect=[URLError('synthetic timeout'),fake_response()]) as send:
            self.assertEqual(providers.answer('Интернет',[])['provider'],'cloudru')
        self.assertEqual(send.call_args_list[0].args[0].headers['Authorization'],'Bearer synthetic-lite-admin')
        rows=list(ModelUsage.objects.order_by('created_at'))
        self.assertEqual(len(rows),2);self.assertEqual(rows[0].status,'uncertain');self.assertIsNone(rows[0].cost)
        self.assertEqual(rows[1].input_tokens,100);self.assertEqual(rows[1].cost,Decimal('.002'))
        self.assertEqual(rows[0].request_id,rows[1].request_id)
        self.post(f'keys/{keys[0].id}/',{'input_price':'900'})
        rows[1].refresh_from_db();self.assertEqual(rows[1].input_price,Decimal(10))
        report=self.client.get('/api/skydmin/billing/').json()
        self.assertEqual(report['totals'][0]['calls'],2);self.assertEqual(report['totals'][0]['unknown_cost'],1)

    def test_unknown_usage_or_prices_never_become_known_zero(self):
        with patch('config.providers.urlopen',return_value=fake_response(usage=False)):
            providers.answer('Интернет',[])
        row=ModelUsage.objects.get();self.assertIsNone(row.input_tokens);self.assertIsNone(row.cost)
        report=self.client.get('/api/skydmin/billing/').json()
        self.assertIsNone(report['totals'][0]['cost'])

    def test_currency_and_history_survive_key_deletion(self):
        key=ModelKey.objects.order_by('position').first()
        ModelUsage.objects.create(key=key,key_label=key.label,provider=key.provider,model=key.model,currency='RUB',cost='1.2',status='success')
        ModelUsage.objects.create(key=key,key_label=key.label,provider=key.provider,model=key.model,currency='USD',cost='.2',status='success')
        self.assertEqual(self.client.delete(f'/api/skydmin/keys/{key.id}/').status_code,200)
        report=self.client.get('/api/skydmin/billing/').json()
        self.assertEqual({row['currency'] for row in report['totals']},{'RUB','USD'})
        self.assertEqual(report['total'],2)

    def test_dialogue_filter_redaction_and_cached_ai_summary(self):
        conversation=Conversation.objects.create(revision=2,state={'stage':'router','address':{'name':'Есенина улица 1 к 2','status':'connected'}},
            messages=[{'role':'user','text':'Хочу подключить интернет. Моя почта private@example.test, телефон +7 900 222 33 44. Есенина улица 1 к 2'},
                      {'role':'assistant','text':'Код 123456. skaya_mcp_syntheticsecret73019'}])
        response=self.client.get('/api/skydmin/conversations/?q=Есенина&stage=router').json()
        self.assertEqual(response['total'],1)
        response=self.client.get('/api/skydmin/conversations/?q=хочу подключить').json()
        self.assertEqual(response['total'],1)
        for literal in ('%', "%' OR 1=1 --"):
            response=self.client.get('/api/skydmin/conversations/',{'q':literal})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['total'],0)
        detail=self.client.get(f'/api/skydmin/conversations/{conversation.id}/').json()
        self.assertIsNone(detail['duration_seconds']);self.assertNotIn('skaya_mcp_',json.dumps(detail));self.assertNotIn('123456',json.dumps(detail))
        summary={'summary':'Посетитель интересуется подключением.','prospect_level':'high','evidence':'Хочу подключить интернет.','failure_reason':'Не установлена','next_action':'Уточнить роутер'}
        with patch('config.providers.urlopen',return_value=fake_response(json.dumps(summary,ensure_ascii=False))) as send:
            for _ in range(2):
                response=self.post(f'conversations/{conversation.id}/summary/',{'revision':2})
                self.assertEqual(response.status_code,200,response.content)
                self.assertEqual(response.json()['status'],'ready')
            self.assertEqual(send.call_count,1)
            sent=send.call_args.args[0].data.decode()
            for private in ['private@example.test','Есенина улица 1 к 2','123456','skaya_mcp_','222 33 44']:
                self.assertNotIn(private,sent)
        self.assertEqual(ModelUsage.objects.get().purpose,'analysis')
        self.assertEqual(self.post(f'conversations/{conversation.id}/summary/',{'revision':1}).status_code,409)

    def test_invented_ai_evidence_is_not_a_confirmed_prospect(self):
        row=Conversation.objects.create(revision=1,messages=[{'role':'user','text':'Пока думаю'}])
        summary={'summary':'Думает','prospect_level':'high','evidence':'Я уже готов подключиться','failure_reason':'Неизвестно','next_action':'Уточнить потребность'}
        with patch('config.providers.urlopen',return_value=fake_response(json.dumps(summary))):
            result=self.post(f'conversations/{row.id}/summary/',{'revision':1}).json()
        self.assertEqual(result['data']['prospect_level'],'unknown')

    def test_mcp_settings_revoke_and_audit_do_not_expose_tokens(self):
        conversation=Conversation.objects.create()
        delivery=MailDelivery.objects.create(conversation=conversation,kind='mcp_access',recipient='owner@example.test',event_key='review-mcp')
        access=McpAccess.objects.create(conversation=conversation,delivery=delivery,recipient='owner@example.test',key_hash='a'*64,expires_at=timezone.now()+timedelta(days=1))
        from .mcp_access import active
        self.assertEqual(active(access.id).id,access.id)
        report=self.client.get('/api/skydmin/mcp/').content.decode()
        self.assertNotIn(access.key_hash,report)
        self.assertEqual(self.post(f'mcp/{access.id}/revoke/',{}).status_code,200)
        from .workflow import InputError
        with self.assertRaises(InputError):
            active(access.id)
        response=self.post('mcp/',{'enabled':False,'token_days':2})
        self.assertEqual(response.status_code,200)
        from . import mcp_config
        self.assertFalse(mcp_config.enabled());self.assertEqual(mcp_config.token_days(),2)
        self.assertEqual(self.post('mcp/',{'enabled':True,'token_days':31}).status_code,400)
        self.assertTrue(self.client.get('/api/skydmin/audit/').json()['items'])

    def test_pending_summary_is_not_replayed_and_stale_claim_needs_explicit_refresh(self):
        row=Conversation.objects.create(revision=1,messages=[{'role':'user','text':'Думаю'}])
        analysis=ConversationAnalysis.objects.create(conversation=row,revision=1)
        with patch('config.providers.complete') as complete:
            self.assertEqual(self.post(f'conversations/{row.id}/summary/',{'revision':1}).json()['status'],'pending')
            ConversationAnalysis.objects.filter(pk=analysis.pk).update(created_at=timezone.now()-timedelta(seconds=121))
            self.assertEqual(self.post(f'conversations/{row.id}/summary/',{'revision':1}).json()['status'],'uncertain')
            complete.assert_not_called()
        with patch('config.providers.complete',return_value={'text':None,'provider':'unavailable'}) as complete:
            for _ in range(2):
                self.assertEqual(self.post(f'conversations/{row.id}/summary/',{'revision':1,'refresh':_==0}).json()['status'],'unavailable')
            self.assertEqual(complete.call_count,1)

    def test_website_and_mcp_share_usage_and_timestamped_events(self):
        from .services import execute_event
        for channel in ('web','mcp'):
            row=Conversation.objects.create()
            with patch('config.providers.urlopen',return_value=fake_response()):
                execute_event(row,'text',{'value':'Объясните отличие скорости интернета от покрытия Wi-Fi'},0,lambda *args:None,channel=channel)
            row.refresh_from_db()
            self.assertIsNotNone(row.last_activity_at)
            self.assertTrue(all(message.get('at') for message in row.messages))
            self.assertEqual(row.conversationevent_set.get().channel,channel)
            self.assertEqual(ModelUsage.objects.get(conversation=row).purpose,'dialogue')


@override_settings(**SETTINGS)
@patch.dict(os.environ, ENV)
class KeyConcurrencyTests(TransactionTestCase):
    def test_simultaneous_disables_preserve_one_active_key(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        model_keys.ensure_policy()
        ids=list(ModelKey.objects.values_list('id',flat=True));barrier=Barrier(2)
        def disable(key_id):
            connections.close_all()
            try:
                barrier.wait(timeout=5)
                model_keys.save_key({'enabled':False},key_id)
                return 'ok'
            except Exception as error:
                return type(error).__name__
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(disable,ids))
        self.assertEqual(sorted(result),['InputError','ok'])
        self.assertEqual(ModelKey.objects.filter(enabled=True,deleted_at=None).count(),1)
