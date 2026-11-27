"""Read only the isolated SMTP sink for browser tests; never use with real mail."""
import base64
from email import policy
from email.parser import BytesParser
import json
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parent.parent
result = {'count': 0, 'code': None, 'receipt': False, 'manager': False}
for path in (root / 'local-data/mailbox').glob('*.eml'):
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    recipient = message.get('To', '')
    body = message.get_body(preferencelist=('plain',)).get_content()
    if sys.argv[1] in recipient:
        result['count'] += 1
        if 'код подтверждения:' in body:
            result['code'] = re.search(r'код подтверждения: (\d{6})', body).group(1)
        if 'С выбором помогла Ская' in body:
            result['receipt'] = True
            html = message.get_body(preferencelist=('html',)).get_content()
            image = next(part.get_payload(decode=True) for part in message.walk() if part.get_content_maintype() == 'image')
            html = html.replace('cid:skaya-mascot', 'data:image/png;base64,' + base64.b64encode(image).decode())
            (root / 'local-data/ui-check/mail-preview.html').write_text(html, encoding='utf-8')
    if 'manager@example.test' in recipient and sys.argv[1] in body:
        result['manager'] = True
print(json.dumps(result))
