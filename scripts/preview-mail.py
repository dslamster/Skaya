"""Render synthetic local email previews; never use visitor data or real codes."""
import base64
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.template.loader import render_to_string

context = {'code': '123456', 'number': 'DEMO-014', 'address': 'Учебный адрес 1',
           'tariff': 'Учебный тариф · 100 Мбит/с', 'equipment': 'Свой роутер', 'activation': None,
           'terms': 'Условия демонстрационного примера', 'contact': 'visitor@example.test',
           'channel': 'email', 'address_note': 'Адрес учебный.', 'catalogue_date': '27.11.2026'}
image = 'data:image/png;base64,' + base64.b64encode((root / 'backend/config/assets/skaya-mail.png').read_bytes()).decode()
for kind in ('code', 'receipt', 'manager'):
    html = render_to_string('mail/message.html', {**context, 'kind': kind})
    assert 'Ская<span' not in html and '<script' not in html and 'onclick' not in html
    if kind == 'code':
        assert 'На связи, ваша Ская' in html and '>123456</span>' in html
    (root / f'local-data/ui-check/mail-{kind}-014.html').write_text(html.replace('cid:skaya-mascot', image), encoding='utf-8')
print('PASS: three synthetic templates; brand/signature, no scripts or fake copy button')
