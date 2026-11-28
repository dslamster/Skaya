"""Safe full file update for 011–020; no database changes or visitor records."""
import hashlib
import ast
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from dotenv import dotenv_values

root = Path(__file__).resolve().parent.parent
build = sys.argv[1] if len(sys.argv) > 1 else '011'
assert build in ('011', '012', '013', '014', '015', '016', '017', '018', '019', '020', '022', '023', '025', '026', '027', '028', '030', '031', '032', '033', '034', '035', '036', '037'), 'Unsupported release'
entries = {}
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public')]:
    for source in sorted((root / directory).rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts or source.suffix == '.pyc':
            continue
        if source.is_symlink() or source.name.startswith('.env') or source.suffix in ('.eml', '.sql', '.sqlite3'):
            raise SystemExit('Private or unexpected file in package')
        entries[(Path(target) / source.relative_to(root / directory)).as_posix()] = source.read_bytes()
assert 'public/index.html' in entries and 'backend/config/dialogue.py' in entries
entries[f'BUILD-{build}.md'] = (root / f'deployment/BUILD-{build}.md').read_bytes()
entries['CHECKS.md'] = (root / f'docs/build-{build}-checks.md').read_bytes()
if build in ('022', '023', '025', '026', '027', '028', '030', '031', '032', '033', '034', '035', '036', '037'):
    entries['docs/mcp.md'] = (root / 'docs/mcp.md').read_bytes()
if build in ('030', '031', '032', '033', '034', '035', '036', '037'):
    entries['docs/skydmin.md']=(root/'docs/skydmin.md').read_bytes()
    entries['scripts/configure-admin-key.py']=(root/'scripts/configure-admin-key.py').read_bytes()
entries['env.example'] = (root / '.env.example').read_bytes()
if build in ('031','032','033','034','035','036','037'):
    entries['sql/031-instructions.sql']=(root/'releases/031-instructions.sql').read_bytes()
    assert 'public/skydmin/index.html' in entries and 'backend/config/migrations/0007_assistant_instructions.py' in entries
    tree=ast.parse(entries['backend/config/assistant_instructions.py'].decode('utf-8'))
    base=next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='BASE_INSTRUCTIONS' for target in node.targets))
    assert not any(base[:100].encode('utf-8') in data for name,data in entries.items() if name.startswith('public/')), 'Base prompt entered public files'
if build in ('032','033','034','035','036','037'):
    entries['docs/respectful-dialogue.md']=(root/'docs/respectful-dialogue.md').read_bytes()
if build in ('033','034','035','036','037'):
    entries['sql/033-primary-instructions.sql']=(root/'releases/033-primary-instructions.sql').read_bytes()
    assert 'backend/config/migrations/0008_primary_instructions.py' in entries
for private in [root/'local-data/skaya-local.env',root/'local-data/skydmin-review.env']:
    if private.exists():
        for name,value in dotenv_values(private).items():
            if value and len(value)>=16 and ('KEY' in name or 'PASSWORD' in name):
                assert not any(value.encode() in data for data in entries.values()), 'A private value entered the archive'
manifest = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}
entries['MANIFEST.json'] = json.dumps(manifest, indent=2).encode()
archive = root / f'releases/skaya-build-{build}.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
with ZipFile(archive) as bundle:
    assert bundle.testzip() is None
    assert set(bundle.namelist()) == set(manifest) | {'MANIFEST.json'}
    for name, checksum in manifest.items():
        assert hashlib.sha256(bundle.read(name)).hexdigest() == checksum
(root / f'releases/BUILD-{build}.md').write_bytes(entries[f'BUILD-{build}.md'])
(root / f'releases/skaya-build-{build}.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n', encoding='ascii')
print('PASS:', archive.name, archive.stat().st_size, 'bytes; manifest and private-value checks verified;', 'no new schema; prerequisite SQL 031/033 included' if build in ('034','035','036','037') else 'SQL 033 + prerequisite 031 included' if build=='033' else 'prerequisite SQL 031 included; no new schema changes' if build=='032' else 'SQL 031 included' if build=='031' else 'no SQL changes')
