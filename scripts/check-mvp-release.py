import hashlib
import json
import os
from pathlib import Path
import sys
from uuid import uuid4
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
import sqlparse
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

db = settings.DATABASES['default']
if not (settings.DEBUG and db['NAME'] == 'skaya_sandbox' and db['HOST'] == '127.0.0.1' and str(db['PORT']) == '3317'):
    raise SystemExit('Only the isolated local sandbox is allowed')
with ZipFile(ROOT / 'releases/skaya-build-002.zip') as archive:
    names = archive.namelist()
    assert not any(Path(name).name == '.env' or '__pycache__' in name or 'local-data' in name for name in names)
    manifest = json.loads(archive.read('MANIFEST.json'))
    assert set(names) == set(manifest) | {'MANIFEST.json'}
    for name, checksum in manifest.items():
        assert hashlib.sha256(archive.read(name)).hexdigest() == checksum
    patch = archive.read('sql/002-mvp.sql').decode('utf-8')
bootstrap = (ROOT / 'releases/001-bootstrap.sql').read_text(encoding='utf-8')
temporary_name = 'skaya_verify_' + uuid4().hex[:12]
with connection.cursor() as cursor:
    cursor.execute('CREATE DATABASE ' + temporary_name + ' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    try:
        cursor.execute('USE ' + temporary_name)
        for statement in sqlparse.split(bootstrap):
            cursor.execute(statement)
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
        cursor.execute("INSERT INTO config_conversation (id,state,messages,revision,created_at) VALUES ('00000000000000000000000000000001','{}','[]',0,NOW())")
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
        cursor.execute('SELECT COUNT(*) FROM config_conversation')
        assert cursor.fetchone()[0] == 1, 'Patch must preserve conversations'
        cursor.execute('SELECT COUNT(*) FROM config_application')
        assert cursor.fetchone()[0] == 0, 'No applications may be packaged'
        cursor.execute('SELECT COUNT(*) FROM config_demoaddress')
        assert cursor.fetchone()[0] == 6
        cursor.execute('SELECT COUNT(*) FROM config_catalogueentry')
        assert cursor.fetchone()[0] == 8
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        assert executor.migration_plan(executor.loader.graph.leaf_nodes()) == []
    finally:
        cursor.execute('USE skaya_sandbox')
        cursor.execute('DROP DATABASE ' + temporary_name)
print('PASS: ZIP manifest, 001 -> 002 upgrade, repeat patch without duplicates/data loss, migration history')
