"""Synthetic access-letter preview only, never a live MCP key or real recipient."""
import base64
import os
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.template.loader import render_to_string

html = render_to_string('mail/message.html', {'kind':'mcp_access', 'endpoint':'https://skynet.dwashaga.ru/mcp',
    'mcp_key':'PREVIEW_ONLY_NOT_A_VALID_KEY', 'expires_at':'05.12.2026 12:00'})
picture = 'data:image/png;base64,' + base64.b64encode((ROOT / 'backend/config/assets/skaya-mail.png').read_bytes()).decode()
(ROOT / 'local-data/ui-check/mail-mcp-023.html').write_text(html.replace('cid:skaya-mascot',picture),encoding='utf-8')
print('Synthetic MCP letter preview ready; no live key')
