"""Check 010 manifest, safe repeat/upgrade and preservation of existing records."""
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
assert settings.DEBUG and db['NAME'] == 'skaya_sandbox' and db['HOST'] == '127.0.0.1' and str(db['PORT']) == '3317'
with ZipFile(ROOT / 'releases/skaya-build-010.zip') as archive:
    names = archive.namelist()
    assert archive.testzip() is None
    assert not any(Path(name).name == '.env' or '__pycache__' in name or 'local-data' in name or name.endswith('.eml') for name in names)
    manifest = json.loads(archive.read('MANIFEST.json'))
    assert set(names) == set(manifest) | {'MANIFEST.json'}
    for name, checksum in manifest.items():
        assert hashlib.sha256(archive.read(name)).hexdigest() == checksum
    patch = archive.read('sql/010-data.sql').decode('utf-8')
temporary = 'skaya_verify_' + uuid4().hex[:12]
with connection.cursor() as cursor:
    cursor.execute('CREATE DATABASE ' + temporary + ' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    try:
        cursor.execute('USE ' + temporary)
        for file in ['001-bootstrap.sql', '002-mvp.sql', '005-mail.sql']:
            for statement in sqlparse.split((ROOT / 'releases' / file).read_text(encoding='utf-8')):
                cursor.execute(statement)
        cursor.execute("INSERT INTO config_conversation (id,state,messages,revision,created_at) VALUES ('00000000000000000000000000000001','{}','[]',0,NOW())")
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
        cursor.execute("SELECT entries FROM config_cataloguesnapshot WHERE status='seed'")
        baseline = json.loads(cursor.fetchone()[0])
        assert len(baseline) == 8 and isinstance(baseline[0], dict)
        cursor.execute('SELECT payload FROM config_addresscache WHERE id=1')
        assert len(json.loads(cursor.fetchone()[0])['homes']) == 4200
        cursor.execute('SELECT COUNT(*) FROM config_demoaddress')
        assert cursor.fetchone()[0] == 33
        cursor.execute("UPDATE config_catalogueentry SET data=JSON_SET(data,'$.price',999) WHERE `key`='want-100'")
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
        cursor.execute("SELECT JSON_EXTRACT(data,'$.price') FROM config_catalogueentry WHERE `key`='want-100'")
        assert int(cursor.fetchone()[0]) == 999, 'Repeat patch must not overwrite newer data'
        cursor.execute('SELECT COUNT(*) FROM config_conversation')
        assert cursor.fetchone()[0] == 1
        for table in ['config_application', 'config_maildelivery']:
            cursor.execute('SELECT COUNT(*) FROM ' + table)
            assert cursor.fetchone()[0] == 0
        cursor.execute('SELECT COUNT(*) FROM config_cataloguesnapshot')
        assert cursor.fetchone()[0] == 2, 'Repeat patch must not duplicate history'
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        assert executor.migration_plan(executor.loader.graph.leaf_nodes()) == []
    finally:
        cursor.execute('USE skaya_sandbox')
        cursor.execute('DROP DATABASE ' + temporary)
print('PASS: ZIP manifest, 001 -> 002 -> 005 -> 010, repeat without overwriting newer data, preserved conversations/history, no visitor exports, migrations')
