"""Verify 021 archive and repeatable schema upgrade in a disposable local database."""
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
assert settings.DEBUG and db['NAME'] == 'skaya_sandbox' and str(db['PORT']) == '3317' and db['HOST'] == '127.0.0.1'
with ZipFile(ROOT / 'releases/skaya-build-021.zip') as archive:
    assert archive.testzip() is None
    manifest = json.loads(archive.read('MANIFEST.json'))
    assert set(archive.namelist()) == set(manifest) | {'MANIFEST.json'}
    for name, checksum in manifest.items():
        assert hashlib.sha256(archive.read(name)).hexdigest() == checksum
        assert not (Path(name).name == '.env' or 'local-data' in name or name.endswith('.eml'))
    patch = archive.read('sql/021-mcp.sql').decode('utf-8')
temporary = 'skaya_verify_' + uuid4().hex[:12]
with connection.cursor() as cursor:
    cursor.execute('CREATE DATABASE ' + temporary + ' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    try:
        cursor.execute('USE ' + temporary)
        for file in ['001-bootstrap.sql', '002-mvp.sql', '005-mail.sql', '010-data.sql', '021-mcp.sql']:
            for statement in sqlparse.split((ROOT / 'releases' / file).read_text(encoding='utf-8')):
                cursor.execute(statement)
        cursor.execute("INSERT INTO config_conversation (id,state,messages,revision,created_at) VALUES ('00000000000000000000000000000001','{}','[]',0,NOW())")
        cursor.execute("INSERT INTO config_maildelivery (id,event_key,conversation_id,kind,recipient,status,created_at,updated_at) VALUES ('00000000000000000000000000000002','fixture','00000000000000000000000000000001','mcp_access','fixture@example.test','accepted',NOW(),NOW())")
        cursor.execute("INSERT INTO config_mcpaccess (id,conversation_id,recipient,key_hash,enabled,expires_at,created_at,delivery_id) VALUES ('00000000000000000000000000000003','00000000000000000000000000000001','fixture@example.test',REPEAT('a',64),1,NOW()+INTERVAL 1 DAY,NOW(),'00000000000000000000000000000002')")
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
        cursor.execute('SELECT COUNT(*) FROM config_mcpaccess')
        assert cursor.fetchone()[0] == 1
        cursor.execute('SELECT COUNT(*) FROM config_conversation')
        assert cursor.fetchone()[0] == 1
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        assert executor.migration_plan(executor.loader.graph.leaf_nodes()) == []
    finally:
        cursor.execute('USE skaya_sandbox')
        cursor.execute('DROP DATABASE ' + temporary)
print('PASS: ZIP manifest, SQL upgrade through 021 and repeat preserve dialogue/key, migration history consistent')
