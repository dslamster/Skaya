"""Package only allowlisted sources and generated frontend; never private data."""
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

release_id = 'skaya-build-001'
destination = ROOT / 'releases'
destination.mkdir(exist_ok=True)
archive = destination / (release_id + '.zip')
if not (ROOT / 'frontend/dist/index.html').is_file():
    raise SystemExit('Build frontend before packaging')
sql = [
    '-- Сборка 001. Только для пустой выделенной БД MySQL/MariaDB.',
    '-- Альтернатива manage.py migrate, не применять поверх существующих таблиц.',
    'SET NAMES utf8mb4;',
]
with connection.cursor() as cursor:
    for table in ('django_migrations', 'django_content_type'):
        cursor.execute('SHOW CREATE TABLE ' + table)
        sql.append(cursor.fetchone()[1] + ';')
    cursor.execute('SELECT app, name, applied FROM django_migrations ORDER BY id')
    for app, name, applied in cursor.fetchall():
        if app != 'contenttypes':
            raise SystemExit('Unexpected migration in build-001 database; refusing export')
        # Migration names are from a fixed allowlist, no user data are exported.
        if name not in ('0001_initial', '0002_remove_content_type_name'):
            raise SystemExit('Unexpected migration name')
        sql.append("INSERT INTO django_migrations (app, name, applied) VALUES ('contenttypes', '%s', '%s');" % (name, applied.isoformat(sep=' ')))
entries = {}
def add_tree(source, target):
    for path in sorted(source.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts and not path.name.endswith('.pyc'):
            if path.is_symlink() or path.name.startswith('.env'):
                raise SystemExit('Unexpected private file or symlink: ' + str(path))
            entries[str(Path(target) / path.relative_to(source)).replace('\\', '/')] = path.read_bytes()
add_tree(ROOT / 'backend', 'backend')
add_tree(ROOT / 'frontend/dist', 'public')
add_tree(ROOT / 'deployment', 'deployment')
entries['env.example'] = (ROOT / '.env.example').read_bytes()
entries['CHECKS.md'] = (ROOT / 'docs/build-001-checks.md').read_bytes()
entries['sql/001-bootstrap.sql'] = ('\n\n'.join(sql) + '\n').encode('utf-8')
manifest = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}
entries['MANIFEST.json'] = json.dumps(manifest, indent=2, ensure_ascii=False).encode('utf-8')
with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
(destination / '001-bootstrap.sql').write_bytes(entries['sql/001-bootstrap.sql'])
(destination / 'BUILD-001.md').write_bytes(entries['deployment/BUILD-001.md'])
print(str(archive))
checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
(destination / (release_id + '.sha256')).write_text(checksum + '  ' + archive.name + '\n', encoding='ascii')
print('SHA256 ' + checksum)
