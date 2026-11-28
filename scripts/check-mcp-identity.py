"""Official MCP SDK over local HTTP: company identity in an ongoing conversation."""
import asyncio
from datetime import timedelta
import hashlib
import os
from pathlib import Path
import secrets
import sys
from copy import deepcopy

root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root/'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.conf import settings
from django.utils import timezone
from config.models import Conversation, McpAccess, MailDelivery
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import httpx2

assert settings.DEBUG and settings.DATABASES['default']['NAME']=='skaya_sandbox' and str(settings.DATABASES['default']['PORT'])=='3317'
row=Conversation.objects.create(state={'stage':'router','housing':'flat','needs':'family'})
before=deepcopy(row.state)
delivery=MailDelivery.objects.create(conversation=row,kind='mcp_access',recipient='identity@example.test',event_key='identity:'+secrets.token_hex(12))
raw='skaya_mcp_'+secrets.token_urlsafe(32)
access=McpAccess.objects.create(conversation=row,delivery=delivery,recipient=delivery.recipient,key_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=timezone.now()+timedelta(hours=1))

async def check():
    async with httpx2.AsyncClient(headers={'Authorization':'Bearer '+raw},timeout=30) as http:
        async with streamable_http_client('http://127.0.0.1:8000/mcp',http_client=http,terminate_on_close=False) as streams:
            async with ClientSession(*streams) as client:
                info=await client.initialize()
                assert info.server_info.version=='1.2.0'
                assert 'из какой ты компании' in info.instructions
                result=await client.call_tool('skaya_dialogue_get',{})
                bundle=result.structured_content
                assert bundle['assistant']['company']=='SkyNet'
                for text in ('Из какой ты компании?', 'А какую компанию представляешь?', 'Чей ты помощник?'):
                    result=await client.call_tool('skaya_message',{'text':text,'revision':bundle['revision']})
                    assert not result.is_error
                    assert any('виртуальный помощник компании SkyNet' in item.text for item in result.content)
                    bundle=result.structured_content
                    assert bundle['state']['stage']=='router'
                    assert bundle['assistant']['company']=='SkyNet'
                result=await client.call_tool('skaya_message',{'text':'Блядь, объясни тариф и MCP','revision':bundle['revision']})
                assert not result.is_error
                bundle=result.structured_content
                assert bundle['messages'][-2]['text']=='Б***ь, объясни тариф и MCP'
                assert any('уважительном тоне' in item.text for item in result.content)
                assert all('Блядь' not in item.text for item in result.content)
                assert bundle['state']['stage']=='router'
                assert 'без грубых выражений' in bundle['messages'][-1]['text']

try:
    asyncio.run(check())
    row.refresh_from_db()
    assert row.state==before
    print('PASS: official MCP SDK/real HTTP, company identity and respectful tone, masked history, selection preserved; no model, email or application needed')
finally:
    McpAccess.objects.filter(pk=access.id).update(enabled=False)
