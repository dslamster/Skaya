"""Official MCP SDK over real local HTTP; synthetic dialogue and isolated SMTP only."""
import asyncio
from datetime import timedelta
from email import policy
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.conf import settings
from django.utils import timezone
from config.models import Conversation, McpAccess, MailDelivery, Application
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import httpx2

assert settings.DEBUG and settings.DATABASES['default']['NAME'] == 'skaya_sandbox'
assert str(settings.DATABASES['default']['PORT']) == '3317'
recipient = 'mcp-sdk-' + secrets.token_hex(8) + '@example.test'
conversation = Conversation.objects.create()
raw = 'skaya_mcp_' + secrets.token_urlsafe(32)
delivery = MailDelivery.objects.create(conversation=conversation, kind='mcp_access', recipient=recipient, event_key='sdk:' + secrets.token_hex(12))
access = McpAccess.objects.create(conversation=conversation, recipient=recipient, key_hash=hashlib.sha256(raw.encode()).hexdigest(), expires_at=timezone.now()+timedelta(hours=1), delivery=delivery)

def confirmation_code():
    for file in (ROOT / 'local-data/mailbox').glob('*.eml'):
        message = BytesParser(policy=policy.default).parsebytes(file.read_bytes())
        if recipient in message.get('To', ''):
            body = message.get_body(preferencelist=('plain',)).get_content()
            found = re.search(r'Код подтверждения заявки: (\d{6})', body)
            if found:
                return found.group(1)
    raise AssertionError('No confirmation in isolated SMTP sink')

async def main():
    async with httpx2.AsyncClient(headers={'Authorization': 'Bearer '+raw}, timeout=60) as http:
        async with streamable_http_client('http://127.0.0.1:8000/mcp', http_client=http, terminate_on_close=False) as streams:
            async with ClientSession(*streams) as client:
                info = await client.initialize()
                assert info.server_info.name == 'Ская'
                tools = await client.list_tools()
                assert len(tools.tools) == 8
                prompts = await client.list_prompts()
                assert any(prompt.name == 'skaya' for prompt in prompts.prompts)
                prompt = await client.get_prompt('skaya')
                assert prompt.messages
                async def call(name, **arguments):
                    result = await client.call_tool(name, arguments)
                    assert not result.is_error, result
                    return result.structured_content or json.loads(result.content[0].text)
                state = await call('skaya_dialogue_get')
                catalogue = await call('skaya_catalogue')
                assert catalogue['entries']
                state = await call('skaya_choose', selection='1', revision=state['revision'])
                state = await call('skaya_choose', selection='Квартира', revision=state['revision'])
                actions = [('address','Есенина улица 1 к 2'), ('needs','basic')]
                for action, value in actions:
                    state = await call('skaya_action', action=action, value=value, revision=state['revision'])
                tariff = state['state']['offers'][0]['key']
                for action, value in [('tariff', tariff), ('router','Cudy WR3000'), ('equipment','own'), ('request-code','+7 900 000 00 00')]:
                    state = await call('skaya_action', action=action, value=value, revision=state['revision'])
                demo = state['messages'][-1]['demo_code']
                state = await call('skaya_action', action='verify-code', value=demo, revision=state['revision'])
                prepared = await call('skaya_application_prepare', revision=state['revision'])
                code = await asyncio.to_thread(confirmation_code)
                assert code not in json.dumps(prepared)
                state = await call('skaya_application_submit', confirmation_id=prepared['confirmation_id'], confirmation_code=code, consent=True)
                repeated = await call('skaya_application_submit', confirmation_id=prepared['confirmation_id'], confirmation_code=code, consent=True)
                assert repeated['state']['application_id'] == state['state']['application_id']
                assert state['state']['stage'] == 'done'
                print('PASS: official SDK initialize/list/8 tools, prompt /skaya, catalogue, address, tariff, router, demo contact, real local confirmation email, application and repeat')

try:
    asyncio.run(main())
    assert Application.objects.filter(conversation=conversation).count() == 1
finally:
    McpAccess.objects.filter(pk=access.id).update(enabled=False)
    print('Synthetic MCP key revoked; no key or OTP written to output')
