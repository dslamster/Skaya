"""Read the latest admin OTP from the local SMTP sink only; never connects to mail."""
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path
import re

inbox = Path(__file__).resolve().parent.parent / 'local-data/mailbox'
for path in sorted(inbox.glob('*.eml'), key=lambda item: item.stat().st_mtime, reverse=True):
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    if str(message['Subject']) != 'Вход в панель Скаи' or 'dslam@mail.ru' not in str(message['To']):
        continue
    body = message.get_body(preferencelist=('plain',))
    match = re.search(r'\b[0-9]{6}\b', body.get_content()) if body else None
    if not match:
        continue
    sent = parsedate_to_datetime(message['Date']) if message['Date'] else datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - sent).total_seconds()
    if age >= 300:
        print('Latest code expired. Click Get code in /skydmin, then run this command again.')
    else:
        print('Local admin code:', match.group())
        print('Remaining validity: approximately', max(0, int(300-age)), 'seconds')
    break
else:
    print('No admin email yet. Request a code in /skydmin first.')
