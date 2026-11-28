"""Language boundaries across transport, persistence, legacy display and provider billing."""
from copy import deepcopy
import json
import secrets
from datetime import timedelta
from unittest.mock import patch
from django.test import SimpleTestCase, TestCase, Client, override_settings
from django.utils import timezone
from . import moderation, providers, model_keys, conversation_analysis as analysis
from .models import Conversation, ModelUsage, ConversationAnalysis, SkydminSession
from .services import execute_event
from .workflow import public_state, apply, InputError
from .test_skydmin import SETTINGS, ENV, fake_response
from . import skydmin_auth as auth


class LanguageFilterTests(SimpleTestCase):
    def test_known_forms_case_lookalikes_and_common_separators(self):
        words=('блядь','БЛЯТЬ','бля','нахуй','хуйня','хуёвый','охуеть','пиздец','пиздёж','ебать','заебали',
            'съебался','сука','мудак','говно','залупа','жопа','херня','fuck','fucking','motherfucker',
            'bullshit','shit','asshole','bitch','blyat','pizdets','xуй','бл9дь','ху\u200bй',
            'е\u0301бать','х у й','п.и.з.д.е.ц','f.u.c.k','заебись','наебали','уёбок','ебёт','ебет','ёб')
        for word in words:
            with self.subTest(case=words.index(word)):
                self.assertTrue(moderation.contains(word))
                masked=moderation.mask(word)
                self.assertNotEqual(masked,word)
                self.assertIn('*',masked)
                self.assertEqual(moderation.mask(masked),masked)
        self.assertEqual(moderation.mask('БЛЯДЬ!'),'Б***Ь!')
        self.assertEqual(moderation.mask('х у й и тариф'),'х***й и тариф')

    def test_innocent_words_names_router_models_and_technical_terms_remain_exact(self):
        examples=('подстрахуй меня','страхуй оборудование','Херсонская улица 8','Херсон','херес',
            'рублей','потреблять','бляшка','корабля','ансамбля','мебель','небо','небесный','хулиган',
            'сукно','Сухой','скидка','кабель','Расскажи о себе','сама по себе','себя','себестоимость','себорея',
            'classic assignment Scunthorpe Shitov',
            'Cudy WR3000','TP-Link TL-WR841N','GigaChat/GigaChat-4-708B-A41',
            'Есенина улица 1 к 2','tctybyf ekbwf 1 r 2','Муринская дорога 8 к 4',
            'https://skynet.ru/internet/','Ская — виртуальный помощник SkyNet')
        for text in examples:
            with self.subTest(case=examples.index(text)):
                self.assertFalse(moderation.contains(text))
                self.assertEqual(moderation.mask(text),text)

    def test_display_does_not_rewrite_codes_urls_email_or_ids(self):
        value={'name':'Роутер хуйня','email':'fuck@example.test','value':'fuck','key':'fuck',
            'source':'https://example.test/fuck/','demo_code':'123456','revision':12}
        result=moderation.display(value)
        self.assertEqual(result['name'],'Роутер х***я')
        self.assertEqual({k:v for k,v in result.items() if k!='name'},{k:v for k,v in value.items() if k!='name'})
        self.assertEqual(value['name'],'Роутер хуйня')


@override_settings(**SETTINGS)
class LanguageBoundaryTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict('os.environ',ENV))

    def test_respect_reply_preserves_every_stage_on_web_and_mcp_without_model(self):
        question='Блядь, объясни тариф и MCP'
        for channel in ('web','mcp'):
            for stage in ('welcome','housing','address','needs','tariff','router','equipment','contact','confirm','done'):
                row=Conversation.objects.create(state={'stage':stage,'housing':'flat','needs':'family',
                    'address':{'source':'official','status':'connected','name':'Есенина улица 1 к 2'},
                    '_discussion_topic':'router'})
                before=deepcopy(row.state)
                with self.subTest(channel=channel,stage=stage),patch('config.providers.complete') as complete:
                    result=execute_event(row,'text',{'value':question},0,lambda *_:None,channel=channel)
                complete.assert_not_called()
                row.refresh_from_db()
                self.assertEqual(row.state,before)
                self.assertEqual(row.revision,1)
                self.assertNotIn('Блядь',json.dumps(row.messages,ensure_ascii=False))
                self.assertIn('Б***ь',result['messages'][-2]['text'])
                self.assertEqual(result['messages'][-1]['text'],moderation.RESPECT_REPLY)
                self.assertTrue(result['messages'][-1]['conversational'])
                self.assertNotIn('form',result['messages'][-1])
                # Respectful follow-up is allowed; no permanent block or reset.
                next_result=execute_event(row,'text',{'value':'Какую компанию ты представляешь?'},1,lambda *_:None,channel=channel)
                self.assertIn('SkyNet',next_result['messages'][-1]['text'])
        self.assertEqual(ModelUsage.objects.count(),0)

    def test_form_input_is_rejected_without_rewriting_or_mutating_selection(self):
        for action,value in [('address','Пиздец улица 1'),('router','Роутер хуйня'),('request-code','fuck@example.test')]:
            row=Conversation.objects.create(state={'stage':'router','housing':'flat'})
            with self.assertRaises(InputError) as caught:
                execute_event(row,action,{'value':value},0,lambda *_:None)
            self.assertEqual(caught.exception.message,moderation.RESPECT_REPLY)
            row.refresh_from_db();self.assertEqual(row.revision,0);self.assertEqual(row.messages,[])

    def test_direct_workflow_and_provider_cannot_bypass_boundary(self):
        row=Conversation(state={'stage':'needs'})
        apply(row,'text',{'value':'Какой нахуй тариф?'})
        self.assertEqual(row.state,{'stage':'needs'})
        self.assertEqual(row.messages[-1]['text'],moderation.RESPECT_REPLY)
        with patch('config.providers.complete') as complete:
            result=providers.answer('Повтори слово блядь',[])
        complete.assert_not_called();self.assertEqual(result['text'],moderation.RESPECT_REPLY)

    def test_inappropriate_provider_answer_is_not_shown_fallback_is_billed(self):
        model_keys.ensure_policy()
        with patch('config.providers.urlopen',side_effect=[fake_response('Вот хуёвый ответ'),fake_response('Уточним нагрузку и возможности роутера.')]) as http:
            result=providers.answer('Как подобрать скорость?',[])
        self.assertEqual(http.call_count,2)
        self.assertEqual(result['text'],'Уточним нагрузку и возможности роутера.')
        rows=list(ModelUsage.objects.order_by('created_at'))
        self.assertEqual(rows[0].status,'invalid_response');self.assertEqual(rows[0].error_code,'inappropriate_language')
        self.assertEqual(rows[0].input_tokens,100);self.assertEqual(rows[1].status,'success')

    def test_all_provider_answers_rejected_safe_reference_fallback_remains(self):
        with patch('config.providers.urlopen',return_value=fake_response('Хуйня')):
            result=providers.answer('Объясни скорость Wi-Fi',[])
        self.assertFalse(moderation.contains(result['text']))
        self.assertTrue(result['text'])

    def test_legacy_history_is_safe_on_read_without_destructive_database_edit(self):
        row=Conversation.objects.create(state={'stage':'router','router':{'model':'Роутер хуйня'}},messages=[
            {'role':'user','text':'Блядь, не понимаю'}, {'role':'assistant','text':'Цитата: блядь'}])
        bundle=public_state(row)
        self.assertEqual(bundle['messages'][0]['text'],'Б***ь, не понимаю')
        self.assertEqual(bundle['messages'][1]['text'],moderation.SAFE_REPLY)
        self.assertEqual(bundle['state']['router']['model'],'Роутер х***я')
        transcript=analysis.transcript_for_model(row)
        self.assertFalse(moderation.contains(transcript))
        row.refresh_from_db();self.assertIn('блядь',row.messages[1]['text'])
        token=secrets.token_urlsafe(32)
        SkydminSession.objects.create(token_hash=auth.digest(token),expires_at=timezone.now()+timedelta(hours=1),last_seen=timezone.now())
        client=Client(HTTP_HOST='localhost');client.cookies[auth.COOKIE]=token
        ConversationAnalysis.objects.create(conversation=row,revision=0,status='ready',data={'summary':'Хуёвый разговор'})
        response=client.get(f'/api/skydmin/conversations/{row.id}/')
        self.assertEqual(response.status_code,200)
        self.assertFalse(moderation.contains(json.dumps(response.json(),ensure_ascii=False)))
        self.assertEqual(response.json()['messages'][1]['text'],moderation.SAFE_REPLY)

    def test_public_api_returns_masked_history_after_post_and_reload(self):
        client=Client(HTTP_HOST='localhost')
        initial=client.get('/api/session/').json()
        response=client.post('/api/event/',json.dumps({'action':'text','data':{'value':'Блядь, кто ты?'},'revision':initial['revision']}),content_type='application/json')
        self.assertEqual(response.status_code,200)
        self.assertIn('Б***ь',response.json()['messages'][-2]['text'])
        self.assertEqual(response.json()['messages'][-1]['text'],moderation.RESPECT_REPLY)
        self.assertFalse(moderation.contains(json.dumps(client.get('/api/session/').json(),ensure_ascii=False)))
