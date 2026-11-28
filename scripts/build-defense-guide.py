"""Build a single offline HTML artifact. Never reads env, database or conversations."""
import base64
import hashlib
import html
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent.parent
data=json.loads((ROOT/'docs/defense-guide-content.json').read_text(encoding='utf-8'))
e=lambda value:html.escape(str(value),quote=True)

def icon(name):
    paths={'arrow':'<path d="m7 17 10-10M7 7h10v10"/>',
        'search':'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
        'print':'<path d="M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 14h12v8H6z"/>',
        'chevron':'<path d="m6 9 6 6 6-6"/>',
        'copy':'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
        'check':'<path d="m5 12 4 4L19 6"/>',
        'book':'<path d="M12 5c-3-2-7-2-10-1v15c3-1 7-1 10 1 3-2 7-2 10-1V4c-3-1-7-1-10 1v15"/>'}
    return f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths[name]}</svg>'

def searchable(attrs=''):
    return 'data-search '+attrs

features=[]
for index,group in enumerate(data['features'],1):
    items=''.join(f'<article class="feature" data-search><h3>{e(item["title"])}</h3><p>{e(item["body"])}</p></article>' for item in group['items'])
    features.append(f'<section class="feature-group" data-group><div class="group-head"><span class="group-number">{index:02}</span><div><h2>{e(group["title"])}</h2><p>{e(group["lead"])}</p></div></div><div class="feature-grid">{items}</div></section>')
faq=''.join(f'<details class="faq-item" data-search><summary>{e(item["q"])}{icon("chevron")}</summary><p>{e(item["a"])}</p></details>' for item in data['faq'])
scenarios=[]
for item in data['scenarios']:
    steps=''.join(f'<li>{e(step)}</li>' for step in item['steps'])
    scenarios.append(f'''<details class="scenario" id="{e(item['id'])}" data-search data-category="{e(item['category'])}"{' open' if item['id']=='S-01' else ''}>
<summary><span class="scenario-number">{e(item['id'])}</span><span class="summary-main"><span class="eyebrow">{e(item['category'])}</span><h3>{e(item['title'])}</h3><span class="summary-preview">{e(item['situation'])}</span></span><span class="expand-icon">{icon('chevron')}</span></summary>
<div class="scenario-body"><div class="scene-quote"><div class="quote-heading"><span class="eyebrow">С чего начать разговор</span><button class="copy-button" type="button" data-copy="{e(item['id'])}" aria-label="Скопировать фразу для {e(item['id'])}">{icon('copy')}<span>Скопировать</span></button></div><blockquote id="phrase-{e(item['id'])}">{e(item['opening'])}</blockquote></div>
<div class="scene-columns"><section><h4>Что показать на экране</h4><ol class="steps">{steps}</ol></section><div class="scene-result"><h4>Результат для человека</h4><p>{e(item['outcome'])}</p><h4>Что подчеркнуть на защите</h4><p>{e(item['point'])}</p><span class="small-pill">{e(item['demo'])}</span></div></div><div class="boundary"><strong>Честная граница</strong><p>{e(item['boundary'])}</p></div></div></details>''')
tech=[]
for index,item in enumerate(data['technology'],1):
    files=''.join(f'<li><code>{e(path)}</code></li>' for path in item['files'])
    checks = ('<section class="source-block"><h4>Что именно проверяем</h4><ol class="steps">' +
        ''.join(f'<li>{e(check)}</li>' for check in item['checks']) + '</ol></section>') if item.get('checks') else ''
    tech.append(f'''<details class="tech-item" id="tech-{index:02}" data-search><summary><span class="scenario-number">{index:02}</span><span class="summary-main"><h3>{e(item['title'])}</h3><span class="summary-preview">{e(item['simple'])}</span></span><span class="expand-icon">{icon('chevron')}</span></summary><div class="tech-body"><p class="tech-explanation">{e(item['how'])}</p>{checks}<div class="boundary"><strong>Что важно не перепутать</strong><p>{e(item['boundary'])}</p></div><div class="source-block"><h4>Где это в проекте</h4><ul>{files}</ul></div></div></details>''')
categories=list(dict.fromkeys(item['category'] for item in data['scenarios']))
filters='<button type="button" class="filter active" aria-pressed="true" data-filter="all">Все ситуации</button>'+''.join(f'<button type="button" class="filter" aria-pressed="false" data-filter="{e(category)}">{e(category)}</button>' for category in categories)
video=''.join(f'''<li><div class="shoot-time">{e(item['time'])}</div><div><h4>{e(item['title'])}</h4><p>{e(item['body'])}</p>{f'<a class="scene-link" href="#scenarios/{e(item["scenario"])}">Открыть сценарий {e(item["scenario"])} {icon("arrow")}</a>' if item['scenario'] else ''}</div></li>''' for item in data['video'])
feature_count=sum(len(group['items']) for group in data['features'])

fontdir=ROOT/'frontend/node_modules/@fontsource-variable/manrope'
def fontface(subset,unicode_range):
    blob=base64.b64encode((fontdir/f'files/manrope-{subset}-wght-normal.woff2').read_bytes()).decode()
    return f"@font-face{{font-family:Manrope;src:url(data:font/woff2;base64,{blob}) format('woff2');font-weight:200 800;font-display:swap;unicode-range:{unicode_range};}}"
fonts=fontface('cyrillic','U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116')+fontface('latin','U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF')
logo=base64.b64encode((ROOT/'frontend/public/skynet-logo.svg').read_bytes()).decode()
favicon=base64.b64encode((ROOT/'frontend/public/favicon.svg').read_bytes()).decode()
# Reuse the actual product mascot, do not draw a replacement or a fake screenshot.
mascot=(ROOT/'frontend/src/Mascot.jsx').read_text(encoding='utf-8')
mascot=mascot[mascot.index('<svg'):mascot.index('</svg>')+6]
mascot=re.sub(r'^<svg[^>]+>', '<svg class="guide-mascot" viewBox="0 0 180 190" fill="none" aria-hidden="true">', mascot)
mascot=mascot.replace('${uid}','guide')
mascot=re.sub(r'\{`([^`]+)`\}',r'"\1"',mascot)
for original,normal in {'className':'class','stopColor':'stop-color','stopOpacity':'stop-opacity','strokeWidth':'stroke-width','strokeOpacity':'stroke-opacity','strokeLinecap':'stroke-linecap'}.items():
    mascot=mascot.replace(original,normal)
assert not any(value in mascot for value in ('{','ref=','className','${'))

template=(ROOT/'presentation/skaya-guide.template.html').read_text(encoding='utf-8')
values={'FONTS':fonts,'LOGO':logo,'FAVICON':favicon,'MASCOT':mascot,'FEATURES':''.join(features),
    'FAQ':faq,'SCENARIOS':''.join(scenarios),'TECHNOLOGY':''.join(tech),'FILTERS':filters,'VIDEO':video,
    'FEATURE_COUNT':feature_count,'SCENARIO_COUNT':len(scenarios),'TECH_COUNT':len(tech),
    'VERSION':data['version'],'DATE':data['date'],'FONT_LICENSE':e((fontdir/'LICENSE').read_text(encoding='utf-8'))}
for key,value in values.items():
    template=template.replace('{{'+key+'}}',str(value))
assert not re.search(r'\{\{[A-Z_]+\}\}',template)
output=ROOT/'presentation/skaya-guide.html'
output.write_text(template,encoding='utf-8')
preview=ROOT/'local-data/defense-guide'
preview.mkdir(parents=True,exist_ok=True)
(preview/'index.html').write_bytes(output.read_bytes())
with ZipFile(ROOT/'presentation/skaya-guide.zip','w',ZIP_DEFLATED) as archive:
    archive.write(output,output.name)
    archive.write(ROOT/'presentation/SKAYA-GUIDE.md','SKAYA-GUIDE.md')
print('Built:',output.name,output.stat().st_size,'bytes;',feature_count,'features;',len(scenarios),'scenarios;',len(tech),'technical explanations')
print('SHA256:',hashlib.sha256(output.read_bytes()).hexdigest())
