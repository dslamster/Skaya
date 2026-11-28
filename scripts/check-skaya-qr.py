"""Decode the exported, branded PNGs, including the central mascot."""
from pathlib import Path
import json
import sys
from PIL import Image
import zxingcpp
from urllib.request import Request,urlopen

root=Path(__file__).resolve().parent.parent
items=[('hosting','https://skynet.dwashaga.ru/'),('guide','https://skynet.dwashaga.ru/skaya-public.html')]
items.append(('video','https://kinescope.io/xuhBrALBH3Dr2R6uYLbzWk'))
if len(sys.argv)>1:
    items=[item for item in items if item[0] in sys.argv[1:]]
report=[]
for name,url in items:
    picture=Image.open(root/f'presentation/qr-codes/skaya-qr-{name}.png').convert('RGB')
    results=[]
    for width in (2000,1000,600,420,320,260):
        resized=picture.resize((width,round(picture.height*width/picture.width)),Image.Resampling.LANCZOS)
        decoded=zxingcpp.read_barcode(resized)
        assert decoded is not None and decoded.text==url,(name,width,decoded)
        results.append(width)
    rotated=picture.resize((600,696),Image.Resampling.LANCZOS).rotate(12,expand=True,fillcolor='white',resample=Image.Resampling.BICUBIC)
    decoded=zxingcpp.read_barcode(rotated)
    assert decoded is not None and decoded.text==url,(name,'rotation')
    try:
        with urlopen(Request(url,method='HEAD'),timeout=20) as response:
            status=response.status;final_url=response.url
    except Exception as error:
        status=str(error);final_url=None
    report.append({'file':name,'url':url,'decoded_widths':results,'rotated_12_degrees':True,'http_status':status,'final_url':final_url})
    print(name,'decoded all sizes and rotation; HTTP',status)
out=root/'local-data/ui-check/qr-codes';out.mkdir(parents=True,exist_ok=True)
(out/'checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
