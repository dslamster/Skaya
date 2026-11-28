"""Crop existing product captures; do not synthesize UI or results."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import json

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'local-data/pitch-screens-qa'
items=[
 ('tariff','local-data/short-video-qa/detail-42.png',(1235,12,1906,838)),
 ('mcp-agent','local-data/pitch-screens-qa/mcp-source.png',(750,25,1655,320)),
 ('mcp-web','local-data/ui-check/mcp-continuation-390.png',(22,220,369,690)),
 ('address','local-data/pitch-screens-qa/address-source.png',(1235,12,1906,831)),
 ('analysis','local-data/ui-check/admin/conversation-wide.png',(155,233,475,651)),
]
report=[]
for name,source,box in items:
    image=Image.open(ROOT/source).convert('RGBA').crop(box)
    mask=Image.new('L',image.size,0)
    radius=42 if name in ('tariff','address') else 18
    ImageDraw.Draw(mask).rounded_rectangle((3,3,image.width-4,image.height-4),radius=radius,fill=255)
    image.putalpha(mask)
    image.save(OUT/f'{name}.png',optimize=True)
    report.append(dict(name=name,source=source,crop=box,size=image.size))
(OUT/'sources.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
