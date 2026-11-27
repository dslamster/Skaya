"""Build 005 from explicit safe directories; export schema, never user/mail rows."""
import hashlib
import json
import os
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.db import connection

entries = {}
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public'), ('deployment', 'deployment')]:
    for source in sorted((ROOT / directory).rglob('*')):
        if source.is_file() and '__pycache__' not in source.parts and source.suffix != '.pyc':
            if source.is_symlink() or source.name.startswith('.env') or source.suffix == '.eml':
                raise SystemExit('Private file or symlink in package input')
            entries[(Path(target) / source.relative_to(ROOT / directory)).as_posix()] = source.read_bytes()
assert 'public/index.html' in entries and 'backend/config/assets/skaya-mail.png' in entries
with connection.cursor() as cursor:
    cursor.execute('SHOW CREATE TABLE config_maildelivery')
    ddl = cursor.fetchone()[1].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1)
sql = "-- Build 005. Apply after 002. No user data.\nSET NAMES utf8mb4;\n" + ddl + ";\n" + """
INSERT INTO django_migrations (app,name,applied)
SELECT 'config','0003_maildelivery',NOW(6) WHERE NOT EXISTS
(SELECT 1 FROM django_migrations WHERE app='config' AND name='0003_maildelivery');
"""
entries['sql/005-mail.sql'] = sql.encode('utf-8')
entries['env.example'] = (ROOT / '.env.example').read_bytes()
entries['CHECKS.md'] = (ROOT / 'docs/build-005-checks.md').read_bytes()
entries['MANIFEST.json'] = json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}, indent=2).encode()
destination = ROOT / 'releases'
archive = destination / 'skaya-build-005.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
(destination / '005-mail.sql').write_bytes(entries['sql/005-mail.sql'])
(destination / 'BUILD-005.md').write_bytes(entries['deployment/BUILD-005.md'])
(destination / 'skaya-build-005.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n', encoding='ascii')
print(archive.name, archive.stat().st_size, 'bytes')
