"""Embed original vector assets in a self-contained motion-design source."""
from pathlib import Path
import base64
import re

root=Path(__file__).resolve().parent.parent
out=root/'presentation/video-bookends'
out.mkdir(exist_ok=True)
template=(root/'presentation/video-bookends.template.html').read_text(encoding='utf-8')
mascot=(root/'frontend/src/Mascot.jsx').read_text(encoding='utf-8')
mascot=mascot[mascot.index('<svg'):mascot.index('</svg>')+6]
mascot=re.sub(r'^<svg[^>]+>', '<svg viewBox="0 0 180 190" fill="none" aria-hidden="true">',mascot)
mascot=mascot.replace('${uid}','video')
mascot=re.sub(r'\{`([^`]+)`\}',r'"\1"',mascot)
for original,normal in {'className':'class','stopColor':'stop-color','stopOpacity':'stop-opacity','strokeWidth':'stroke-width','strokeOpacity':'stroke-opacity','strokeLinecap':'stroke-linecap'}.items(): mascot=mascot.replace(original,normal)
assert '{' not in mascot
def icon(paths): return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+paths+'</svg>'
values={
 'PIN':icon('<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>'),
 'SPARK':icon('<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/>'),
 'WIFI':icon('<path d="M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M8.5 16a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="20" r=".6"/>')}
template=template.replace('<img class="logo" src="{{LOGO}}" alt="SkyNet">','<div class="logo" role="img" aria-label="SkyNet">{{LOGO}}</div>')
template=template.replace('</style>','.logo svg{width:100%;height:100%}</style>')
logo=(root/'frontend/public/skynet-logo.svg').read_text(encoding='utf-8').replace('<svg ', '<svg viewBox="0 0 205 120" ',1)
for mode in ('intro','outro'):
    scene_logo=logo
    for ident in re.findall(r'id="([^"]+)"',logo):
        scene_logo=scene_logo.replace('id="'+ident+'"','id="'+mode+'-'+ident+'"').replace('url(#'+ident+')','url(#'+mode+'-'+ident+')')
    template=template.replace('{{LOGO}}',scene_logo,1)
    template=template.replace('{{MASCOT}}',mascot.replace('video-',mode+'-'),1)
for key,value in values.items(): template=template.replace('{{'+key+'}}',value)
assert '{{' not in template
(out/'skaya-bookends.html').write_text(template,encoding='utf-8')
print('Built standalone animation source')
