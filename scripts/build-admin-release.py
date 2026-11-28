"""Build 029: source/schema only, never export local admin or visitor records."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from dotenv import dotenv_values

root = Path(__file__).resolve().parent.parent
revision = '-r2'  # Keep the original 029 archive as a reproducible regression fixture.
entries = {}
for directory, target in [('backend','backend'),('frontend/dist','public')]:
    for source in sorted((root/directory).rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts or source.suffix=='.pyc':
            continue
        if source.is_symlink() or source.name.startswith('.env') or source.suffix in ('.eml','.sql','.sqlite3'):
            raise SystemExit('Unexpected private input: '+source.name)
        entries[(Path(target)/source.relative_to(root/directory)).as_posix()] = source.read_bytes()
for source,target in [
    ('releases/029-skydmin.sql','sql/029-skydmin.sql'),
    ('deployment/BUILD-029.md','BUILD-029.md'),('docs/build-029-checks.md','CHECKS.md'),
    ('docs/skydmin.md','docs/skydmin.md'),('docs/mcp.md','docs/mcp.md'),('.env.example','env.example'),
    ('scripts/configure-admin-key.py','scripts/configure-admin-key.py'),
]:
    entries[target]=(root/source).read_bytes()
if revision:
    entries['SQL-029-REPAIR.md']=(root/'deployment/SQL-029-REPAIR.md').read_bytes()
    entries['SQL-029-CHECKS.md']=(root/'docs/build-029-r2-checks.md').read_bytes()
assert 'public/index.html' in entries and 'public/skydmin/index.html' in entries
assert 'backend/config/migrations/0006_skydmin.py' in entries
for private in [root/'local-data/skaya-local.env',root/'local-data/skydmin-review.env']:
    if private.exists():
        for name,value in dotenv_values(private).items():
            if value and len(value)>=16 and ('KEY' in name or 'PASSWORD' in name):
                assert not any(value.encode() in data for data in entries.values()), 'A private value entered the archive'
manifest={name:hashlib.sha256(data).hexdigest() for name,data in sorted(entries.items())}
entries['MANIFEST.json']=json.dumps(manifest,indent=2).encode()
archive=root/f'releases/skaya-build-029{revision}.zip'
with ZipFile(archive,'w',ZIP_DEFLATED) as bundle:
    for name,data in sorted(entries.items()):
        bundle.writestr(name,data)
with ZipFile(archive) as bundle:
    assert bundle.testzip() is None
    assert set(bundle.namelist())==set(manifest)|{'MANIFEST.json'}
    for name,checksum in manifest.items():
        assert hashlib.sha256(bundle.read(name)).hexdigest()==checksum
    assert not any(name.startswith(('local-data/','frontend/node_modules/')) or '/.env' in name for name in bundle.namelist())
(root/f'releases/BUILD-029{revision}.md').write_bytes(entries['BUILD-029.md'])
(root/f'releases/skaya-build-029{revision}.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n',encoding='ascii')
print('PASS:',archive.name,archive.stat().st_size,'bytes;',len(entries),'files; manifest and private-value checks passed')
