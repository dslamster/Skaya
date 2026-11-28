"""Generate branded, high-error-correction QR cards using actual vector assets."""
import base64
import html
from pathlib import Path
import re
import sys
import qrcode

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'presentation/qr-codes'
OUT.mkdir(exist_ok=True)
ITEMS=[('hosting','Ская на хостинге','https://skynet.dwashaga.ru/','ПЕРЕЙТИ К СКАЕ'),('guide','Памятка по Скае','https://skynet.dwashaga.ru/skaya-public.html','ОТКРЫТЬ ПАМЯТКУ')]
ITEMS.append(('video','Видео о Скае','https://kinescope.io/xuhBrALBH3Dr2R6uYLbzWk','СМОТРЕТЬ ВИДЕО'))
if len(sys.argv)>1:
    ITEMS=[item for item in ITEMS if item[0] in sys.argv[1:]]
mascot=(ROOT/'frontend/src/Mascot.jsx').read_text(encoding='utf-8')
mascot=mascot[mascot.index('<svg'):mascot.index('</svg>')+6]
mascot=re.sub(r'^<svg[^>]+>','<svg viewBox="0 0 180 190" fill="none">',mascot)
mascot=mascot.replace('${uid}','qr')
mascot=re.sub(r'\{`([^`]+)`\}',r'"\1"',mascot)
for original,normal in {'className':'class','stopColor':'stop-color','stopOpacity':'stop-opacity','strokeWidth':'stroke-width','strokeOpacity':'stroke-opacity','strokeLinecap':'stroke-linecap'}.items(): mascot=mascot.replace(original,normal)
assert '{' not in mascot
logo=base64.b64encode((ROOT/'frontend/public/skynet-logo.svg').read_bytes()).decode()
for name,title,url,action in ITEMS:
    qr=qrcode.QRCode(version=5,error_correction=qrcode.constants.ERROR_CORRECT_H,box_size=18,border=4)
    qr.add_data(url);qr.make(fit=False)
    matrix=qr.get_matrix();unit=18;originx=95;originy=162
    parts=[f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1160" viewBox="0 0 1000 1160"><title>{html.escape(title)}</title><desc>QR-код: {html.escape(url)}</desc><rect x="1" y="1" width="998" height="1158" rx="40" fill="#f5f8f2" stroke="#d7e5cd" stroke-width="2"/><image href="data:image/svg+xml;base64,{logo}" x="74" y="58" width="96" height="60"/><text x="570" y="95" text-anchor="middle" fill="#497736" font-family="Arial,sans-serif" font-weight="700" font-size="22" letter-spacing="2">СКАЯ · НА ВАШЕЙ ВОЛНЕ</text><rect x="64" y="137" width="872" height="872" rx="34" fill="white" stroke="#dbe8d3" stroke-width="2"/>''']
    finders=[(4,4),(4,34),(34,4)]
    for row,line in enumerate(matrix):
        for col,dark in enumerate(line):
            if dark and not any(y<=row<y+7 and x<=col<x+7 for y,x in finders):
                parts.append(f'<rect x="{originx+col*unit}" y="{originy+row*unit}" width="18" height="18" rx="1.8" fill="#243b2f"/>')
    for row,col in finders:
        x=originx+col*unit;y=originy+row*unit
        for inset,size,radius,color in [(0,126,17,'#243b2f'),(18,90,9,'white'),(36,54,7,'#3e8128')]:
            parts.append(f'<rect x="{x+inset}" y="{y+inset}" width="{size}" height="{size}" rx="{radius}" fill="{color}"/>')
    cx=originx+len(matrix)*unit/2;cy=originy+len(matrix)*unit/2
    parts.append(f'<rect x="{cx-63}" y="{cy-63}" width="126" height="126" rx="21" fill="white"/>')
    parts.append(mascot.replace('<svg ',f'<svg x="{cx-55}" y="{cy-58}" width="110" height="116" ',1))
    parts.append(f'<text x="500" y="1065" text-anchor="middle" font-family="Arial,sans-serif" font-size="43" font-weight="700" fill="#243b2f">{html.escape(title)}</text><text x="500" y="1113" text-anchor="middle" font-family="Arial,sans-serif" font-size="18" letter-spacing="2" fill="#497736">{action}</text></svg>')
    (OUT/f'skaya-qr-{name}.svg').write_text(''.join(parts),encoding='utf-8')
    print('Created QR:',name,url)
