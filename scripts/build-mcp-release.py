"""Package 021: files and schema only. Never export MCP credentials or visitor records."""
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
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public')]:
    for source in sorted((ROOT / directory).rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts or source.suffix == '.pyc':
            continue
        if source.is_symlink() or source.name.startswith('.env') or source.suffix in ('.eml', '.sql', '.sqlite3'):
            raise SystemExit('Private or unexpected package input')
        entries[(Path(target) / source.relative_to(ROOT / directory)).as_posix()] = source.read_bytes()
sql = ['-- Build 021. Schema only, after 010. Equivalent to config migration 0005.', 'SET NAMES utf8mb4;']
with connection.cursor() as cursor:
    for table in ['config_mcpaccess', 'config_mcpconfirmation']:
        cursor.execute('SHOW CREATE TABLE ' + table)
        sql.append(cursor.fetchone()[1].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';')
name = '0005_mcpaccess_mcpconfirmation'
sql.append("INSERT INTO django_migrations (app,name,applied) SELECT 'config','%s',NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name='%s');" % (name, name))
patch = ('\n\n'.join(sql)+'\n').encode('utf-8')
assert b'skaya_mcp_' not in patch and b'INSERT INTO config_mcp' not in patch
entries['sql/021-mcp.sql'] = patch
for source, target in [('deployment/BUILD-021.md', 'BUILD-021.md'), ('docs/build-021-checks.md', 'CHECKS.md'), ('docs/mcp.md', 'docs/mcp.md'), ('.env.example', 'env.example')]:
    entries[target] = (ROOT / source).read_bytes()
entries['MANIFEST.json'] = json.dumps({name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}, indent=2).encode()
destination = ROOT / 'releases'
archive = destination / 'skaya-build-021.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
(destination / '021-mcp.sql').write_bytes(patch)
(destination / 'BUILD-021.md').write_bytes(entries['BUILD-021.md'])
(destination / 'skaya-build-021.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n', encoding='ascii')
print(archive.name, archive.stat().st_size, 'bytes; schema-only SQL', len(patch), 'bytes')
