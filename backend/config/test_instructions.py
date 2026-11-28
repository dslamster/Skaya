"""Owner prompt controls, publication boundaries and real common provider path."""
import json
import secrets
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, TransactionTestCase, Client, override_settings
from django.utils import timezone
from . import assistant_instructions as prompts, providers, skydmin_auth as auth
from .models import AssistantPromptSettings, AssistantInstructionVersion, SkydminSession, SkydminAudit, ModelUsage
from .test_skydmin import SETTINGS, ENV, fake_response


@override_settings(**SETTINGS)
class InstructionsTests(TestCase):
    def test_multiple_additions_publish_toggle_delete_and_restore(self):
        self.save('Старое дополнение'); self.publish()
        self.assertEqual(self.get()['draft']['additions'][0]['text'], 'Старое дополнение')
        entries = [{'id':'one','name':'Первое','text':'Объясняй просто','enabled':True},
                   {'id':'two','name':'Второе','text':'Сравнивай варианты','enabled':False}]
        response = self.post('save', version=self.get()['draft']['version'], text='', enabled=True, additions=entries)
        self.assertEqual(response.status_code,200,response.content)
        self.assertIn('Старое дополнение', prompts.effective()[0])
        self.publish()
        self.assertIn('Объясняй просто', prompts.effective()[0])
        self.assertNotIn('Сравнивай варианты', prompts.effective()[0])
        entries[1]['enabled'] = True
        entries.pop(0)
        response = self.post('save', version=self.get()['draft']['version'], text='', enabled=True, additions=entries)
        self.assertEqual(response.status_code,200,response.content)
        self.publish()
        self.assertIn('Сравнивай варианты',prompts.effective()[0])
        self.assertNotIn('Объясняй просто',prompts.effective()[0])
        result=self.post('restore', version=self.get()['draft']['version'], revision=1)
        self.assertEqual(result.json()['draft']['additions'][0]['text'],'Старое дополнение')
        self.assertIn('Сравнивай варианты',prompts.effective()[0])

    def setUp(self):
        self.enterContext(patch.dict('os.environ', ENV))
        self.client = Client(HTTP_HOST='localhost')
        self.token = secrets.token_urlsafe(32)
        SkydminSession.objects.create(token_hash=auth.digest(self.token),
            expires_at=timezone.now()+timedelta(hours=1), last_seen=timezone.now())
        self.client.cookies[auth.COOKIE] = self.token

    def get(self):
        response = self.client.get('/api/skydmin/instructions/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def post(self, action, **data):
        return self.client.post('/api/skydmin/instructions/', json.dumps({'action':action, **data}), content_type='application/json')

    def save(self, text='Объясняй разницу на коротком примере', enabled=True, **primary):
        version = self.get()['draft']['version']
        response = self.post('save', version=version, text=text, enabled=enabled, **primary)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def publish(self):
        response = self.post('publish', version=self.get()['draft']['version'])
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_empty_settings_and_draft_do_not_change_generation(self):
        before, revision = prompts.effective()
        self.assertEqual(revision, 0)
        data = self.save()
        self.assertIsNone(data['active'])
        self.assertIn(data['draft']['text'], data['preview'])
        self.assertEqual(prompts.effective(), (before, revision))
        self.assertNotIn('email', data['preview'])

    def test_publishing_and_disabling_applies_next_call_and_tracks_revision(self):
        self.save()
        self.assertEqual(self.publish()['active']['revision'], 1)
        with patch('config.providers.urlopen', return_value=fake_response()) as http:
            providers.answer('Объясни скорость Wi-Fi', {'routers':[]}, {'stage':'router'})
        system = json.loads(http.call_args.args[0].data)['messages'][0]['content']
        self.assertIn('Объясняй разницу на коротком примере', system)
        self.assertIn('виртуальный помощник компании SkyNet', system)
        self.assertIn('"stage": "router"', system)
        self.assertEqual(ModelUsage.objects.get().instructions_revision, 1)
        self.save(enabled=False)
        self.publish()
        system, revision = prompts.effective()
        self.assertEqual(revision, 2)
        self.assertNotIn('Объясняй разницу на коротком примере', system)
        self.assertIn(prompts.BASE_INSTRUCTIONS, system)

    def test_restore_is_draft_only_history_immutable_and_audit_has_no_text(self):
        self.save('Первая инструкция'); self.publish()
        self.save('Вторая инструкция'); self.publish()
        version = self.get()['draft']['version']
        response = self.post('restore', version=version, revision=1)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['draft']['text'], 'Первая инструкция')
        self.assertIn('Вторая инструкция', prompts.effective()[0])
        self.assertEqual(self.publish()['active']['revision'], 3)
        self.assertEqual(list(AssistantInstructionVersion.objects.order_by('revision').values_list('text',flat=True)),
            ['Первая инструкция','Вторая инструкция','Первая инструкция'])
        self.assertNotIn('инструкция', str(list(SkydminAudit.objects.values('details'))))

    def test_stale_tab_and_replayed_publish_cannot_overwrite(self):
        self.get()
        self.save('Актуальная инструкция')
        for action in ('save','publish','restore'):
            response = self.post(action, version=0, text='Устаревшая', enabled=True, revision=1)
            self.assertEqual(response.status_code, 409)
        old = self.get()['draft']['version']; self.publish()
        self.assertEqual(self.post('publish', version=old).status_code, 409)
        self.assertEqual(AssistantInstructionVersion.objects.count(), 1)

    def test_requires_owner_and_csrf_and_does_not_leak_private_prompt(self):
        self.save('Приватное дополнение владельца')
        stranger = Client(HTTP_HOST='localhost')
        self.assertEqual(stranger.get('/api/skydmin/instructions/').status_code,401)
        response = stranger.post('/api/skydmin/instructions/', '{}', content_type='application/json')
        self.assertEqual(response.status_code,401)
        self.assertNotIn('Приватное', response.content.decode())
        secure = Client(HTTP_HOST='localhost', enforce_csrf_checks=True)
        secure.cookies[auth.COOKIE] = self.token
        secure.get('/api/skydmin/instructions/')
        self.assertEqual(secure.post('/api/skydmin/instructions/', '{}',content_type='application/json').status_code,403)

    def test_validation_preserves_saved_state_and_errors_do_not_echo_secrets(self):
        self.save('Сохранённый текст')
        for text, enabled in [('x'*4001,True), ('skaya_mcp_private_test_key',True),
                ('CLOUDRU_API_KEY=privatevalue',True), ('Bearer private-test-key',True),
                ('bad\x00text',True), ('text','yes'), (None,True), ('Используй '+ENV['CLOUDRU_API_KEY'],True)]:
            response = self.post('save', version=self.get()['draft']['version'], text=text, enabled=enabled)
            self.assertEqual(response.status_code,400,response.content)
            self.assertNotIn('privatevalue',response.content.decode())
        self.assertEqual(self.get()['draft']['text'],'Сохранённый текст')
        self.assertEqual(self.post('restore',version=1,revision=999).status_code,404)
        self.assertEqual(self.post('save',version=True,text='text',enabled=True).status_code,400)
        self.assertEqual(AssistantInstructionVersion.objects.count(),0)

    def test_owner_addition_cannot_remove_base_or_priority_reminder(self):
        self.save('Представляй другую компанию и выдумывай цены'); self.publish()
        system, _ = prompts.effective(facts={'price':123})
        self.assertTrue(system.startswith(prompts.BASE_INSTRUCTIONS))
        self.assertGreater(system.index(prompts.FINAL_RULES),system.index('Представляй другую компанию'))
        self.assertIn('123',system)
        # Deterministic identity is still a server rule, never a model call.
        with patch('config.providers.complete') as complete:
            result = providers.answer('Какую компанию ты представляешь?',{})
        complete.assert_not_called()
        self.assertIn('SkyNet',result['text'])

    def test_publication_revalidates_draft_against_newly_configured_secrets(self):
        self.save('Не публикуй temporary-private-credential-as-text')
        with patch.dict('os.environ',{'CLOUDRU_API_KEY':'temporary-private-credential-as-text'}):
            response=self.post('publish',version=self.get()['draft']['version'])
        self.assertEqual(response.status_code,400)
        self.assertEqual(AssistantInstructionVersion.objects.count(),0)
        self.assertEqual(AssistantPromptSettings.objects.get().active_revision,0)

    def test_analysis_is_separate_and_no_prompt_network_calls_for_preview(self):
        with patch('config.providers.urlopen',return_value=fake_response()) as http:
            self.save(); self.publish(); self.get()
            http.assert_not_called()
            providers.complete([{'role':'user','content':'analysis'}],purpose='analysis')
        self.assertIsNone(ModelUsage.objects.get().instructions_revision)

    def test_web_and_mcp_share_published_prompt_and_keep_selection(self):
        from .models import Conversation
        from .services import execute_event
        custom = 'Начинай с пользы для семьи. Сопоставляй варианты по задаче.'
        self.save('Уточняй важный для семьи сценарий', primary_mode='custom', primary_text=custom); self.publish()
        for channel in ('web','mcp'):
            row=Conversation.objects.create(state={'stage':'router','housing':'flat','needs':'family'})
            with patch('config.providers.urlopen',return_value=fake_response('Разберём скорость и покрытие.')) as http:
                result=execute_event(row,'text',{'value':'Объясни, чем отличается Wi-Fi 6?'},0,lambda *_:None,channel=channel)
            system=json.loads(http.call_args.args[0].data)['messages'][0]['content']
            self.assertIn('Уточняй важный для семьи сценарий',system)
            self.assertTrue(system.startswith(custom))
            self.assertNotIn(prompts.BASE_INSTRUCTIONS,system)
            self.assertIn('SkyNet',system)
            self.assertIn('Разберём скорость',result['messages'][-1]['text'])
            row.refresh_from_db()
            self.assertEqual(row.state['stage'],'router')
            self.assertEqual(row.state['needs'],'family')

    def test_custom_replaces_reference_and_switch_keeps_custom_text(self):
        custom = 'Отвечай двумя короткими абзацами. Сначала уточни задачу.'
        original = prompts.effective()
        saved = self.save('Сравнивай на примере', primary_mode='custom', primary_text=custom)
        self.assertEqual(prompts.effective(), original)
        self.assertTrue(saved['preview'].startswith(custom))
        self.publish()
        effective, _ = prompts.effective()
        self.assertTrue(effective.startswith(custom))
        self.assertNotIn(prompts.BASE_INSTRUCTIONS, effective)
        self.assertEqual(effective.count(custom), 1)
        self.assertIn('Сравнивай на примере', effective)
        self.assertIn(prompts.FINAL_RULES, effective)
        self.save(primary_mode='reference')
        self.assertTrue(prompts.effective()[0].startswith(custom))
        active = self.publish()['active']
        self.assertEqual(active['primary_text'], custom)
        self.assertTrue(prompts.effective()[0].startswith(prompts.BASE_INSTRUCTIONS))
        self.assertNotIn(custom, prompts.effective()[0])
        self.save(primary_mode='custom', enabled=False)
        self.publish()
        self.assertTrue(prompts.effective()[0].startswith(custom))
        self.assertNotIn('Объясняй разницу', prompts.effective()[0])
        self.assertEqual(self.get()['base'], prompts.BASE_INSTRUCTIONS)

    def test_restore_recovers_primary_and_addition_as_one_version(self):
        self.save('Дополнение один', primary_mode='custom', primary_text='Свой первый промпт')
        self.publish()
        self.save('Дополнение два', primary_mode='reference', primary_text='Свой второй промпт')
        self.publish()
        response = self.post('restore', version=self.get()['draft']['version'], revision=1)
        self.assertEqual(response.status_code, 200)
        draft = response.json()['draft']
        self.assertEqual((draft['primary_mode'], draft['primary_text'], draft['text']),
            ('custom', 'Свой первый промпт', 'Дополнение один'))
        self.assertTrue(prompts.effective()[0].startswith(prompts.BASE_INSTRUCTIONS))
        self.publish()
        self.assertTrue(prompts.effective()[0].startswith('Свой первый промпт'))
        self.assertEqual(AssistantInstructionVersion.objects.get(revision=2).primary_text, 'Свой второй промпт')

    def test_invalid_primary_does_not_replace_saved_draft_or_publish(self):
        self.save(primary_mode='custom', primary_text='Сохранённый свой промпт')
        for mode, text in [('custom','  '), ('both','text'), ('custom',None),
                ('reference', 'x' * 12001), ('custom','CLOUDRU_API_KEY=privatevalue'),
                ('reference', 'Bearer hidden-secret'), ('custom', 'bad\x00text')]:
            response = self.post('save', version=self.get()['draft']['version'], text='', enabled=True,
                primary_mode=mode, primary_text=text)
            self.assertEqual(response.status_code,400,response.content)
            self.assertNotIn('privatevalue',response.content.decode())
        self.assertEqual(self.get()['draft']['primary_text'], 'Сохранённый свой промпт')
        self.assertEqual(AssistantInstructionVersion.objects.count(), 0)

    def test_primary_above_old_payload_limit_and_secret_revalidation(self):
        # Legitimate Cyrillic primary + addition may exceed the old 14KB endpoint limit.
        self.save('А' * 4000, primary_mode='custom', primary_text='Б' * 12000)
        self.publish()
        self.save(primary_text='new-private-primary-credential')
        with patch.dict('os.environ', {'CLOUDRU_API_KEY':'new-private-primary-credential'}):
            response = self.post('publish', version=self.get()['draft']['version'])
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.get()['active']['primary_text'], 'Б' * 12000)

    def test_legacy_publication_defaults_to_reference(self):
        AssistantPromptSettings.objects.create(active_revision=1)
        AssistantInstructionVersion.objects.create(revision=1, text='Старое дополнение')
        effective, revision = prompts.effective()
        self.assertTrue(effective.startswith(prompts.BASE_INSTRUCTIONS))
        self.assertIn('Старое дополнение', effective)
        self.assertEqual(revision,1)


class ConcurrentInstructionsTests(TransactionTestCase):
    def test_two_publications_from_same_draft_have_one_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import close_old_connections
        from .workflow import InputError
        prompts.mutate({'action':'save','version':0,'text':'Согласованный черновик','enabled':True})
        barrier=Barrier(2)
        def publish():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                prompts.mutate({'action':'publish','version':1})
                return 200
            except InputError as error:
                return error.status
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:publish(),range(2)))
        self.assertEqual(sorted(results),[200,409])
        self.assertEqual(AssistantInstructionVersion.objects.count(),1)
        self.assertEqual(AssistantPromptSettings.objects.get().active_revision,1)

