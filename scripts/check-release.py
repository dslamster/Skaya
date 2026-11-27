"""Validate the archive and bootstrap in a newly created local test database."""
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
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

db = settings.DATABASES['default']
if not (settings.DEBUG and db['NAME'] == 'skaya_sandbox' and db['HOST'] == '127.0.0.1' and str(db['PORT']) == '3317'):
    raise SystemExit('Only local disposable database checks are allowed')
with ZipFile(ROOT / 'releases/skaya-build-001.zip') as archive:
    names = archive.namelist()
    assert all(not name.startswith('/') and '..' not in Path(name).parts for name in names)
    assert not any('.env' == Path(name).name or '__pycache__' in name or 'local-data' in name for name in names)
    manifest = json.loads(archive.read('MANIFEST.json'))
    assert set(names) == set(manifest) | {'MANIFEST.json'}
    for name, expected in manifest.items():
        assert hashlib.sha256(archive.read(name)).hexdigest() == expected
    sql = archive.read('sql/001-bootstrap.sql').decode('utf-8')
statements = [statement.strip() for statement in '\n'.join(
    line for line in sql.splitlines() if not line.startswith('--')).split(';') if statement.strip()]
test_name = 'skaya_verify_' + uuid4().hex[:12]
with connection.cursor() as cursor:
    cursor.execute('CREATE DATABASE ' + test_name + ' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    try:
        cursor.execute('USE ' + test_name)
        for statement in statements:
            cursor.execute(statement)
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        assert executor.migration_plan(executor.loader.graph.leaf_nodes()) == []
        cursor.execute('SELECT COUNT(*) FROM django_content_type')
        assert cursor.fetchone()[0] == 0
    finally:
        cursor.execute('USE skaya_sandbox')
        cursor.execute('DROP DATABASE ' + test_name)
print('PASS: archive allowlist, manifest hashes, SQL import and Django migration consistency')
