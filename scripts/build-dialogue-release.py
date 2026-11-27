"""Build 011: safe full file update; no database changes or visitor records."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parent.parent
entries = {}
for directory, target in [('backend', 'backend'), ('frontend/dist', 'public')]:
    for source in sorted((root / directory).rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts or source.suffix == '.pyc':
            continue
        if source.is_symlink() or source.name.startswith('.env') or source.suffix in ('.eml', '.sql', '.sqlite3'):
            raise SystemExit('Private or unexpected file in package')
        entries[(Path(target) / source.relative_to(root / directory)).as_posix()] = source.read_bytes()
assert 'public/index.html' in entries and 'backend/config/dialogue.py' in entries
entries['BUILD-011.md'] = (root / 'deployment/BUILD-011.md').read_bytes()
entries['CHECKS.md'] = (root / 'docs/build-011-checks.md').read_bytes()
entries['env.example'] = (root / '.env.example').read_bytes()
manifest = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(entries.items())}
entries['MANIFEST.json'] = json.dumps(manifest, indent=2).encode()
archive = root / 'releases/skaya-build-011.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED) as bundle:
    for name, data in sorted(entries.items()):
        bundle.writestr(name, data)
with ZipFile(archive) as bundle:
    assert bundle.testzip() is None
    assert set(bundle.namelist()) == set(manifest) | {'MANIFEST.json'}
    for name, checksum in manifest.items():
        assert hashlib.sha256(bundle.read(name)).hexdigest() == checksum
(root / 'releases/BUILD-011.md').write_bytes(entries['BUILD-011.md'])
(root / 'releases/skaya-build-011.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n', encoding='ascii')
print('PASS:', archive.name, archive.stat().st_size, 'bytes; manifest verified; no SQL changes')
