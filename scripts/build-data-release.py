"""Build 010: official public catalogue/address cache only; no visitor records."""
import gzip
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
from config.models import CatalogueState, AddressCache

state = CatalogueState.objects.select_related('snapshot').get(pk=1)
address = AddressCache.objects.get(pk=1)
assert state.status == 'ready' and state.snapshot.status == 'published' and address.status == 'ready'
entries = {}
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public'), ('deployment', 'deployment')]:
    for source in sorted((ROOT / directory).rglob('*')):
        if source.is_file() and '__pycache__' not in source.parts and source.suffix != '.pyc':
            if source.is_symlink() or source.name.startswith('.env') or source.suffix == '.eml':
                raise SystemExit('Private file or symlink in package input')
            entries[(Path(target) / source.relative_to(ROOT / directory)).as_posix()] = source.read_bytes()
assert 'public/index.html' in entries
sql = ['-- Build 010. Apply after 005. Public official data only, no visitor records.', 'SET NAMES utf8mb4;']
with connection.cursor() as cursor:
    def literal(value):
        return connection.connection.literal(value).decode('utf-8')
    def js(value):
        return literal(json.dumps(value, ensure_ascii=False, separators=(',', ':')))
    for table in ['config_cataloguesnapshot', 'config_cataloguestate', 'config_addresscache']:
        cursor.execute('SHOW CREATE TABLE ' + table)
        sql.append(cursor.fetchone()[1].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';')
    sql.append('SET @skaya_install = NOT EXISTS (SELECT 1 FROM config_cataloguestate WHERE id=1 AND snapshot_id IS NOT NULL);')
    sql.append("INSERT INTO config_cataloguesnapshot (id,created_at,status,entries,sources,warnings,error) "
               "SELECT REPLACE(UUID(),'-',''),NOW(6),'seed',COALESCE(JSON_ARRAYAGG(JSON_EXTRACT(data,'$')),JSON_ARRAY()),JSON_ARRAY(),JSON_ARRAY('Previous catalogue preserved before 010'),' ' "
               "FROM config_catalogueentry HAVING @skaya_install;")
    snapshot = state.snapshot
    sql.append('INSERT IGNORE INTO config_cataloguesnapshot (id,created_at,status,entries,sources,warnings,error) VALUES (%s,%s,%s,%s,%s,%s,%s);' % (
        literal(snapshot.id.hex), literal(snapshot.created_at), literal('published'), js(snapshot.entries), js(snapshot.sources), js(snapshot.warnings), literal('')))
    for row in snapshot.entries:
        sql.append('INSERT INTO config_catalogueentry (`key`,data) SELECT %s,%s WHERE @skaya_install ON DUPLICATE KEY UPDATE data=VALUES(data);' % (literal(row['key']), js(row)))
    sql.append('INSERT INTO config_cataloguestate (id,snapshot_id,last_attempt_date,status,attempt_id) VALUES (1,%s,%s,\'ready\',NULL) '
               'ON DUPLICATE KEY UPDATE snapshot_id=IF(@skaya_install,VALUES(snapshot_id),snapshot_id),last_attempt_date=IF(@skaya_install,VALUES(last_attempt_date),last_attempt_date),status=IF(@skaya_install,VALUES(status),status);' % (
                   literal(snapshot.id.hex), literal(state.last_attempt_date)))
    sql.append('INSERT IGNORE INTO config_addresscache (id,payload,checksum,checked_at,last_attempt_date,status) VALUES (1,%s,%s,%s,%s,\'ready\');' % (
        js(address.payload), literal(address.checksum), literal(address.checked_at), literal(address.last_attempt_date)))
    team = json.loads((ROOT / 'backend/config/data/demo-addresses.json').read_text(encoding='utf-8'))
    for row in team:
        sql.append('INSERT IGNORE INTO config_demoaddress (name,housing,status,tariff_keys) VALUES (%s,%s,%s,%s);' % (
            literal(row['name']), literal(row['housing']), literal(row['status']), js(row['tariff_keys'])))
    name = '0004_addresscache_cataloguesnapshot_cataloguestate'
    sql.append("INSERT INTO django_migrations (app,name,applied) SELECT 'config',%s,NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name=%s);" % (literal(name), literal(name)))
patch = ('\n\n'.join(sql) + '\n').encode('utf-8')
entries['sql/010-data.sql'] = patch
entries['sql/010-data.sql.gz'] = gzip.compress(patch, mtime=0)
entries['env.example'] = (ROOT / '.env.example').read_bytes()
entries['CHECKS.md'] = (ROOT / 'docs/build-010-checks.md').read_bytes()
entries['MANIFEST.json'] = json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}, indent=2).encode()
destination = ROOT / 'releases'
archive = destination / 'skaya-build-010.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
(destination / '010-data.sql').write_bytes(patch)
(destination / '010-data.sql.gz').write_bytes(entries['sql/010-data.sql.gz'])
(destination / 'BUILD-010.md').write_bytes(entries['deployment/BUILD-010.md'])
(destination / 'skaya-build-010.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n', encoding='ascii')
print(archive.name, archive.stat().st_size, 'bytes; SQL', len(patch), 'bytes')
