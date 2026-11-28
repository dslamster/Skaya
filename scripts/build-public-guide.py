"""Build a standalone, audience-facing guide from curated public descriptions."""
import base64
import html
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent.parent
e = lambda value: html.escape(value, quote=True)

features = [
 ('Проверяет адрес', 'Подсказывает варианты адреса и показывает известный статус дома: подключён, в планах или подключение не подтверждено. Похожий адрес выбирает сам посетитель.'),
 ('Помогает выбрать тариф', 'Уточняет, как вы пользуетесь интернетом, и предлагает варианты по известным условиям. Доступность конкретного предложения по адресу может требовать дополнительной проверки.'),
 ('Объясняет условия', 'Помогает разобраться в скорости, цене, сроках акции и других известных условиях. Если сведения отсутствуют, не должна заменять их догадкой.'),
 ('Помогает с роутером', 'Объясняет возможности известного оборудования, разницу между скоростью тарифа и качеством Wi-Fi, помогает оценить покрытие и варианты усиления сигнала.'),
 ('Сохраняет ход разговора', 'Можно задать уточняющий вопрос во время подбора и вернуться к тому месту, где остановились. Выбранные параметры остаются в беседе.'),
 ('Понимает ошибку раскладки', 'Если адрес введён на английской раскладке вместо русской, Ская может преобразовать ввод и предложить подходящие варианты.'),
 ('Отправляет итог на почту', 'После подтверждения адреса почты кодом выбранный комплект можно сохранить и получить письмом, если отправка почты настроена. Сейчас сохранение работает как тестовая заявка.'),
 ('Продолжает разговор в другом помощнике', 'Для текущей беседы можно запросить доступ по MCP и продолжить подбор во внешнем совместимом ИИ-помощнике. Личный ключ не следует передавать другим людям.'),
 ('Помогает даже с уточнениями', 'Можно попросить объяснить проще, вернуться к выбору темы или уточнить разницу между оптоволокном и Ethernet. Технология подключения до квартиры проверяется отдельно.'),
 ('Остаётся вежливой', 'Ская просит соблюдать уважительный тон; известные грубые слова в истории показываются с маской. Распознавание всех возможных вариантов написания не гарантируется.'),
]
scenarios = [
 ('Интернет для семьи', 'Дома одновременно работают ноутбуки, телевизор и телефоны.', '«Помоги выбрать интернет для нескольких человек»', 'Расскажите о количестве устройств и привычных занятиях. Ская поможет сравнить подходящие скорости.'),
 ('Работа из дома', 'Нужна стабильная связь для звонков и рабочих задач.', '«Какой тариф подойдёт для видеозвонков и работы?»', 'Обсудите нагрузку, число участников и расположение роутера.'),
 ('Фильмы и игры', 'Вечером смотрят видео и играют в сети.', '«Нужна ли нам самая высокая скорость для фильмов и игр?»', 'Ская объяснит, от чего зависит выбор скорости и почему самая высокая нужна не всегда.'),
 ('Переезд в квартиру', 'До переезда хочется узнать, можно ли подключиться.', '«Проверь, подключён ли мой дом»', 'Введите улицу и номер дома, выберите нужный вариант и посмотрите статус.'),
 ('Интернет для частного дома', 'Нужно узнать доступные условия для дома.', '«Хочу подключить интернет в частный дом»', 'Выберите тип жилья и адрес. Ская покажет доступный статус и поможет продолжить подбор.'),
 ('Ошибка раскладки', 'Название улицы случайно набрано латиницей.', '«Помоги найти адрес — я забыл переключить раскладку»', 'Начните ввод адреса: Ская попробует распознать раскладку и предложить совпадения.'),
 ('Адрес не найден', 'Подходящего дома нет среди результатов.', '«Моего дома нет в списке, что делать?»', 'Уточните адрес. Отсутствие записи не означает, что подключение точно невозможно.'),
 ('Акции и стоимость', 'Важно понять цену и сроки предложения.', '«Какие условия у этой акции?»', 'Ская объяснит известные условия и отметит то, что ещё нужно уточнить.'),
 ('Слабый Wi-Fi в комнате', 'Рядом с роутером интернет работает лучше, чем в дальней комнате.', '«Как улучшить сигнал через несколько стен?»', 'Обсудите планировку и размещение оборудования. Ская поможет разобраться, когда могут пригодиться дополнительные точки.'),
 ('Свой роутер', 'Неясно, подходит ли уже установленное устройство.', '«Мой роутер подойдёт к выбранному тарифу?»', 'Назовите модель: для известных устройств Ская поможет сравнить возможности и ограничения.'),
 ('Непонятный термин', 'В характеристиках встретилось незнакомое слово.', '«Маршрутизатор — это то же самое, что роутер?»', 'Ская объяснит термин простыми словами и поможет вернуться к подбору.'),
 ('Оптоволокно до квартиры', 'Важна именно технология последнего участка подключения.', '«Этот тариф на оптоволокне или Ethernet?»', 'Ская объяснит разницу. Тариф и статус дома сами по себе не подтверждают тип кабеля до квартиры.'),
 ('Нужно подумать', 'Выбор ещё не сделан, хочется вернуться позже.', '«Я пока думаю, можно продолжить позже?»', 'Можно продолжить текущий разговор или выбрать новую тему.'),
 ('Продолжение в привычном помощнике', 'Удобнее обсудить выбор во внешнем ИИ-помощнике.', '«Можем продолжить эту беседу по MCP?»', 'Запросите доступ на почту и подключите его в совместимом приложении.'),
 ('Сохранить результат', 'Хочется обсудить выбранный комплект с близкими.', '«Пришли мой выбор на почту»', 'Подтвердите адрес почты и сохраните выбор, чтобы получить итог письмом.'),
]
technology = [
 ('От вопроса к ответу', 'Ская использует выбранный этап беседы и проверенные сведения о предложениях. Языковая модель помогает объяснять, а действия и их результат проверяются отдельно.'),
 ('Адреса и сведения', 'Для поиска используется справочник адресов и сохранённая копия данных. Если актуальный источник недоступен, могут использоваться последние успешно сохранённые сведения.'),
 ('Если информации недостаточно', 'Неизвестный статус не превращается в отказ, а тариф не доказывает доступность конкретной технологии. Там, где данных нет, требуется уточнение.'),
 ('Подтверждение действий', 'Почтовый адрес подтверждается кодом. Сохранение выбора выполняется после согласия; данные действия проверяются сервером.'),
 ('Настройка и наблюдение', 'Владелец может управлять доступными моделями и инструкциями, изучать историю бесед и учитывать доступные сведения о расходах.'),
 ('Продолжение через MCP', 'Совместимый внешний помощник работает с той же беседой и её выбранными параметрами через ограниченный личный доступ.'),
]

from public_guide_content import groups, technology, boundaries
internal=json.loads((ROOT/'docs/defense-guide-content.json').read_text(encoding='utf-8'))
features=[item for _,_,items in groups for item in items]
scenarios=internal['scenarios']
assert len(features)==38 and len(scenarios)==len(boundaries)==24 and len(technology)==23
chevron='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>'
feature_groups=[]
for index, (title, lead, items) in enumerate(groups, 1):
    cards=''.join(f'<article class="feature" data-search><h3>{e(name)}</h3><p>{e(body)}</p></article>' for name,body in items)
    feature_groups.append(f'<section class="feature-group" data-group><div class="group-head"><span class="group-number">{index:02}</span><div><h2>{e(title)}</h2><p>{e(lead)}</p></div></div><div class="feature-grid">{cards}</div></section>')
scenario_html=[]
for i,item in enumerate(scenarios,1):
    ident=f'S-{i:02}'
    category=item['category']; title=item['title']; situation=item['situation'].replace('материалы заказчикам','материалы клиентам').replace('Будущий абонент нужен для','Интернет нужен для'); phrase=item['opening']; result=item['outcome']; boundary=boundaries[i-1]
    scenario_html.append(f'''<details class="scenario" id="{ident}" data-search data-category="{e(category)}"{' open' if i==1 else ''}><summary><span class="scenario-number">{ident}</span><span class="summary-main"><span class="eyebrow">{e(category)}</span><h3>{e(title)}</h3><span class="summary-preview">{e(situation)}</span></span><span class="expand-icon">{chevron}</span></summary><div class="scenario-body"><div class="scene-quote"><div class="quote-heading"><span class="eyebrow">С чего начать разговор</span><button class="copy-button" type="button" data-copy="{ident}">Скопировать</button></div><blockquote id="phrase-{ident}">{e(phrase)}</blockquote></div><div class="scene-columns"><section><h4>Что можно рассказать Скае</h4><p class="tech-explanation">{e(situation)}</p></section><section class="scene-result"><h4>Чем поможет Ская</h4><p>{e(result)}</p></section></div><div class="boundary"><strong>Что важно учесть</strong><p>{e(boundary)}</p></div></div></details>''')
categories=list(dict.fromkeys(item['category'] for item in scenarios))
filters='<button type="button" class="filter active" aria-pressed="true" data-filter="all">Все ситуации</button>'+''.join(f'<button type="button" class="filter" aria-pressed="false" data-filter="{e(category)}">{e(category)}</button>' for category in categories)
tech_html=''.join(f'<details class="tech-item" data-search><summary><span class="scenario-number">{i:02}</span><span class="summary-main"><h3>{e(title)}</h3><span class="summary-preview">{e(body)}</span></span><span class="expand-icon">{chevron}</span></summary><div class="tech-body"><p class="tech-explanation">{e(body)}</p></div></details>' for i,(title,body) in enumerate(technology,1))
logo=base64.b64encode((ROOT/'frontend/public/skynet-logo.svg').read_bytes()).decode()
mascot=(ROOT/'frontend/src/Mascot.jsx').read_text(encoding='utf-8')
mascot=mascot[mascot.index('<svg'):mascot.index('</svg>')+6]
mascot=re.sub(r'^<svg[^>]+>', '<svg class="guide-mascot" viewBox="0 0 180 190" fill="none" aria-hidden="true">', mascot)
mascot=mascot.replace('${uid}','public').replace('className','class').replace('stopColor','stop-color').replace('stopOpacity','stop-opacity').replace('strokeWidth','stroke-width').replace('strokeOpacity','stroke-opacity').replace('strokeLinecap','stroke-linecap')
mascot=re.sub(r'\{`([^`]+)`\}',r'"\1"',mascot)
assert not any(x in mascot for x in ('{','ref=','className','${'))

template=(ROOT/'presentation/skaya-guide.template.html').read_text(encoding='utf-8')
template=template.replace('</style>', '@media(max-width:900px){.top-actions .text-link{display:inline-flex}}@media(max-width:600px){.top-actions{gap:8px}.top-actions .text-link{font-size:12px;white-space:nowrap}.top-actions .text-link svg{width:14px;height:14px}.topbar{gap:6px}}\n</style>',1)
template=template.replace('<title>Ская — памятка для защиты</title>', '<title>Ская — понятно о домашнем интернете</title>')
template=re.sub(r'<meta name="description"[^>]+>', '<meta name="description" content="Возможности Скаи, жизненные ситуации и понятные ответы о домашнем интернете.">',template)
template=template.replace('Памятка команды для защиты','Помощник по домашнему интернету')
template=template.replace('Что умеет помощница, в каких житейских ситуациях пригодится и как всё работает. Одна точка подготовки к выступлению и подробному видео.','Что умеет Ская, в каких житейских ситуациях пригодится и как помогает разобраться с домашним интернетом.')
template=re.sub(r'<div class="hero-meta">.*?</div></div><div class="mascot-area">', '<div class="hero-meta"><span class="version">На вашей волне</span><span>Понятно о домашнем интернете</span></div></div><div class="mascot-area">',template, count=1)
template=template.replace('Поиск по названию, описанию, реплике и пути к файлу','Поиск по названию, описанию и реплике')
template=template.replace('Например: роутер, MCP, почта, снимок','Например: адрес, роутер, тариф')
template=template.replace('Технологии, данные и правила','Откуда берутся ответы')
start=template.index('<section class="tab-panel" id="features"')
end=template.index('</main>',start)
panels='''<section class="tab-panel" id="features" role="tabpanel" aria-labelledby="tab-features" tabindex="0"><div class="panel-heading"><div><div class="panel-kicker">01 · Возможности</div><h2>Всё, что помогает человеку</h2><p>Ская помогает разобраться в домашнем интернете и подготовить осознанный выбор.</p></div></div><aside class="callout"><strong>О сохранении выбора</strong><p>Сейчас заявка тестовая и автоматически на подключение не передаётся. SMS демонстрационные; отправка писем зависит от настройки почты.</p></aside>'''+''.join(feature_groups)+'''</section>
<section class="tab-panel" id="scenarios" role="tabpanel" aria-labelledby="tab-scenarios" tabindex="0"><div class="panel-heading"><div><div class="panel-kicker">02 · Люди и ситуации</div><h2>Житейские задачи для разговора со Скаей</h2><p>Выберите знакомую ситуацию, чтобы увидеть пример вопроса и узнать, чем может помочь Ская.</p></div></div><aside class="callout blue"><strong>Как пользоваться ситуациями</strong><p>Откройте карточку и посмотрите пример начала разговора. Вопрос можно скопировать и изменить под себя.</p></aside><div class="filters">'''+filters+'''</div>'''+''.join(scenario_html)+'''</section>
<section class="tab-panel" id="technology" role="tabpanel" aria-labelledby="tab-technology" tabindex="0"><div class="panel-heading"><div><div class="panel-kicker">03 · Простыми словами</div><h2>Как устроена помощь</h2><p>Коротко о том, откуда берутся ответы и почему некоторые сведения требуют уточнения.</p></div></div><aside class="callout"><strong>Сначала факты, потом объяснение</strong><p>Ская помогает понять известные условия. Если сведений недостаточно, результат требует уточнения.</p></aside>'''+tech_html+'''</section>
'''
template=template[:start]+panels+template[end:]
template=re.sub(r'<footer>.*?</footer>', '<footer><div class="wrap">Ская · помощник по домашнему интернету SkyNet</div></footer>',template,flags=re.S)
favicon=base64.b64encode((ROOT/'frontend/public/favicon.svg').read_bytes()).decode()
for key,value in {'FONTS':'','LOGO':logo,'FAVICON':favicon,'MASCOT':mascot,'FEATURE_COUNT':len(features),'SCENARIO_COUNT':len(scenarios),'TECH_COUNT':len(technology)}.items():
    template=template.replace('{{'+key+'}}',str(value))
assert not re.search(r'\{\{[A-Z_]+\}\}',template)
output=ROOT/'presentation/skaya-public.html';output.write_text(template,encoding='utf-8')
preview=ROOT/'local-data/public-guide';preview.mkdir(parents=True,exist_ok=True);(preview/'index.html').write_bytes(output.read_bytes())
with ZipFile(ROOT/'presentation/skaya-public.zip','w',ZIP_DEFLATED) as archive: archive.write(output,output.name)
print('Built:',output.name,len(features),'features,',len(scenarios),'situations,',len(technology),'explanations')
