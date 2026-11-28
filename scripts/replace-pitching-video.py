"""Replace only slide 4's embedded video and poster, preserving the deck XML."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import posixpath
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
deck = ROOT / 'docs/pitching/skaya-skynet-signal-onewave.pptx'
video = ROOT / 'docs/pitching/Skaya_demo_60s.mp4'
qa = ROOT / 'local-data/pitching-embed-qa'
backup = qa / 'skaya-skynet-signal-onewave.before-short-video.pptx'
if not backup.exists():
    shutil.copy2(deck, backup)
with ZipFile(backup) as source:
    parts = {item.filename: source.read(item.filename) for item in source.infolist()}
    infos = source.infolist()

media = 'ppt/media/media1.mp4'
poster = 'ppt/media/image3.png'
rels = ET.fromstring(parts['ppt/slides/_rels/slide4.xml.rels'])
assert {r.attrib['Target'] for r in rels if r.attrib['Type'].endswith(('/video', '/media'))} == {'../media/media1.mp4'}
for name, data in parts.items():
    if name.endswith('.rels') and name != 'ppt/slides/_rels/slide4.xml.rels':
        for rel in ET.fromstring(data):
            if rel.attrib.get('TargetMode') == 'External':
                continue
            target = rel.attrib['Target']
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(posixpath.dirname(name)), target))
            assert resolved not in (media, poster), (name, resolved)

parts[media] = video.read_bytes()
parts[poster] = (qa / 'poster.png').read_bytes()
temporary = deck.with_suffix('.replacing.pptx')
with ZipFile(temporary, 'w', ZIP_DEFLATED) as result:
    for info in infos:
        result.writestr(info, parts[info.filename])
with ZipFile(temporary) as result, ZipFile(backup) as original:
    assert result.testzip() is None
    assert result.namelist() == original.namelist()
    changed = [n for n in result.namelist() if result.read(n) != original.read(n)]
    assert set(changed) == {media, poster}, changed
    assert result.read(media) == video.read_bytes()
    names = set(result.namelist())
    for name in names:
        if name.endswith(('.xml', '.rels')):
            root = ET.fromstring(result.read(name))
            if name.endswith('.rels'):
                for rel in root:
                    if rel.attrib.get('TargetMode') == 'External':
                        continue
                    target = rel.attrib['Target']
                    resolved = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(posixpath.dirname(posixpath.dirname(name)), target))
                    assert resolved in names, (name, target)
    slides = [n for n in names if n.startswith('ppt/slides/slide') and n.endswith('.xml')]
    assert len(slides) == 7
    (qa / 'embedded-video.mp4').write_bytes(result.read(media))
assert temporary.stat().st_size < 20_000_000
temporary.replace(deck)
report = dict(presentation=str(deck.relative_to(ROOT)), bytes=deck.stat().st_size,
              slides=len(slides), changed_parts=changed, all_xml_valid=True,
              all_internal_relationships_resolve=True, other_parts_unchanged=True,
              embedded_video_sha256=hashlib.sha256(video.read_bytes()).hexdigest(),
              embedded_video_matches=True, backup=str(backup.relative_to(ROOT)))
(qa / 'package-checks.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
