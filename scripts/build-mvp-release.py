"""Package build 002 with additive schema and reviewed demo fixtures only."""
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
from config.catalogue import ADDRESSES, EQUIPMENT, TARIFFS

entries = {}
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public'), ('deployment', 'deployment')]:
    for source in sorted((ROOT / directory).rglob('*')):
        if source.is_file() and '__pycache__' not in source.parts and source.suffix != '.pyc':
            if source.is_symlink() or source.name.startswith('.env'):
                raise SystemExit('Private file or symlink in package input')
            entries[(Path(target) / source.relative_to(ROOT / directory)).as_posix()] = source.read_bytes()
if 'public/index.html' not in entries or 'public/site-config.json' not in entries:
    raise SystemExit('Build frontend before packaging')
sql = ['-- Сборка 002. Применять после bootstrap 001. Только справочники, без диалогов и заявок.',
       'SET NAMES utf8mb4;', "SET SESSION sql_mode='STRICT_TRANS_TABLES';"]
with connection.cursor() as cursor:
    for table in ['config_catalogueentry', 'config_conversation', 'config_demoaddress', 'config_ratewindow', 'config_application']:
        cursor.execute('SHOW CREATE TABLE ' + table)
        sql.append(cursor.fetchone()[1].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';')
    def literal(value):
        return connection.connection.literal(value).decode('utf-8')
    for item in TARIFFS + EQUIPMENT:
        sql.append('INSERT INTO config_catalogueentry (`key`,data) VALUES (%s,%s) ON DUPLICATE KEY UPDATE data=VALUES(data);' % (
            literal(item['key']), literal(json.dumps(item, ensure_ascii=False))))
    for item in ADDRESSES:
        sql.append('INSERT INTO config_demoaddress (name,housing,status,tariff_keys) VALUES (%s,%s,%s,%s) '
                   'ON DUPLICATE KEY UPDATE housing=VALUES(housing),status=VALUES(status),tariff_keys=VALUES(tariff_keys);' % (
                       literal(item['name']), literal(item['housing']), literal(item['status']), literal(json.dumps(item['tariff_keys']))))
    cursor.execute("SELECT name,applied FROM django_migrations WHERE app='config' ORDER BY id")
    migrations = cursor.fetchall()
    if {name for name, _ in migrations} != {'0001_initial', '0002_alter_demoaddress_name'}:
        raise SystemExit('Unexpected migration set')
    for name, applied in migrations:
        sql.append('INSERT INTO django_migrations (app,name,applied) SELECT \'config\',%s,%s WHERE NOT EXISTS '
                   '(SELECT 1 FROM django_migrations WHERE app=\'config\' AND name=%s);' % (
                       literal(name), literal(applied), literal(name)))
entries['sql/002-mvp.sql'] = ('\n\n'.join(sql) + '\n').encode('utf-8')
entries['env.example'] = (ROOT / '.env.example').read_bytes()
entries['CHECKS.md'] = (ROOT / 'docs/build-002-checks.md').read_bytes()
entries['MANIFEST.json'] = json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}, indent=2).encode()
destination = ROOT / 'releases'
destination.mkdir(exist_ok=True)
archive = destination / 'skaya-build-002.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
(destination / '002-mvp.sql').write_bytes(entries['sql/002-mvp.sql'])
(destination / 'BUILD-002.md').write_bytes(entries['deployment/BUILD-002.md'])
checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
(destination / 'skaya-build-002.sha256').write_text(checksum + '  ' + archive.name + '\n', encoding='ascii')
print(str(archive))
print('SHA256 ' + checksum)
