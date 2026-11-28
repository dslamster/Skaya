"""Conversational replies and conservative separation from structured form input."""
import re

COMPANY_REPLY = ('Я Ская, виртуальный помощник компании SkyNet. '
    'Помогаю с домашним интернетом: проверить адрес, разобраться в тарифах и акциях, подобрать роутер.')


def self_model_question(text):
    """Questions about Skaya's own model, not the visitor's equipment."""
    value = re.sub(r'[^\w\s]', ' ', text.casefold().replace('ё', 'е'))
    if re.search(r'\b(?:роутер\w*|маршрутизатор\w*|телефон\w*|оборудован\w*)\b', value):
        return False
    technical = re.search(r'\b(?:модел\w*|нейросет\w*|llm|ии|искусственн\w* интеллект\w*)\b', value)
    self_reference = re.search(r'\b(?:ты|вы|тебя|вас|твоя|твои|твоей|твоего|твою|ваша|ваш|вашей|себе|ска[яеию]|работаешь|работаете)\b', value)
    return bool(technical and self_reference and re.search(r'\b(?:какая|какой|какую|что|кто|на чем|на какой|расскажи|назови)\b', value))


def company_question(text):
    """Recognize affiliation to the ISP without confusing equipment or AI vendors."""
    value = re.sub(r'[^\w\s]', ' ', text.casefold().replace('ё', 'е'))
    value = re.sub(r'\s+', ' ', value).strip()
    person = re.search(r'\b(?:ты|вы|тебя|вас|тобой|вами|тво[яйеию]|твоей|твоего|ваш[аеиу]?|вашей|вашего|ская|скаю)\b', value)
    organization = re.search(r'\b(?:компани\w*|организац\w*|фирм\w*|провайдер\w*|оператор\w*|бренд\w*)\b', value)
    affiliation = re.search(r'\b(?:представля\w*|принадлеж\w*|относ\w*|работа\w*|помощник\w*|ассистент\w*|бот\w*|называ\w*|отвечаешь|отвечаете)\b', value)
    # Those questions concern the technical provider, not the assistant's company.
    technical = re.search(r'\b(?:модел\w*|нейросет\w*|llm|api)\b', value)
    if technical and not re.search(r'\bпредставля\w*\b', value):
        return False
    implicit_person = re.search(r'\b(?:представляешь|представляете|работаешь|работаете|отвечаешь|отвечаете)\b', value)
    if organization and affiliation and (person or implicit_person):
        return True
    if (person or implicit_person) and re.search(r'\b(?:кого|кому)\b', value) and re.search(r'\b(?:представля\w*|работа\w*|принадлеж\w*)\b', value):
        return True
    if organization and re.search(r'\bкто (?:твой|ваш)\b', value):
        return True
    if organization and re.search(r'\bкак\w*\b', value) and re.search(r'\b(?:помощник|ассистент|бот)\b', value):
        return True
    if person and organization and re.search(r'\b(?:от|из|у)\b|стоит за', value) and re.search(r'\b(?:как\w*|чь\w*|что)\b', value):
        return True
    if re.search(r'\bот (?:чьего|какого) имени\b|\bчьи интересы\b', value):
        return True
    if re.search(r'\b(?:чей|чья|чьим|чьей)\b.*\b(?:помощник|ассистент|бот)\b', value):
        return True
    if re.search(r'\b(?:что|кто) (?:это )?за (?:компания|организация|фирма|провайдер|оператор)\b', value):
        return True
    return bool(person and re.search(r'\b(?:skynet|скай\s?нет|скай\s?нэт)\b', value)
        and ('?' in text or re.search(r'\b(?:ли|или)\b', value)))


def company_reply(text):
    if not company_question(text):
        return None
    # Keep a separate substantive question for the normal consultation path.
    if re.search(r'\b(?:и|еще|заодно)\b.*(?:тариф|акци|роутер|маршрутизатор|подключ|адрес|скорост|цен)', text, re.I):
        return None
    return COMPANY_REPLY


def social_reply(text, state):
    if self_model_question(text):
        return COMPANY_REPLY
    technology = connection_technology_reply(text)
    if technology:
        return technology
    identity = company_reply(text)
    if identity:
        return identity
    value = re.sub(r'[!?.,:;—–-]+', ' ', text.lower().replace('ё', 'е')).strip()
    value = re.sub(r'\s+', ' ', value)
    if re.fullmatch(r'(?:я )?(?:еще думаю|пока думаю|подумаю|еще подумаю|пока не решил[а]?|не определил(?:ся|ась))', value):
        return 'Конечно, не торопитесь. Если захотите сравнить тарифы или разобраться с Wi-Fi, спрашивайте. К подключению можно вернуться в любой момент.'
    if re.fullmatch(r'(?:ну |о )?(?:привет(?:ик)?|здравствуй(?:те)?|доброе утро|добрый день|добрый вечер|доброго дня|хай|салют)(?: ская)?', value):
        return 'Здравствуйте! Я Ская, виртуальный помощник компании SkyNet. Помогу с домашним интернетом: разобраться в тарифах, проверить адрес или роутер. С чего начнём?' if state.get('stage', 'welcome') == 'welcome' else 'Здравствуйте! Рада продолжить. Наш подбор сохранён — можно задать вопрос или вернуться к текущему шагу.'
    if re.fullmatch(r'(?:а )?(?:кто ты(?: такая)?|ты кто|кто такая ская|как тебя зовут|представься|расскажи о себе|что ты умеешь|что ты можешь|чем (?:ты )?можешь помочь|ты (?:бот|человек|ии|живая))', value):
        return 'Я виртуальный помощник Ская, представляю компанию SkyNet. Помогаю физическим лицам разобраться с домашним интернетом: проверить адрес, сравнить тарифы и акции, понять ограничения роутера и собрать подходящий комплект. Я ИИ, а не человек. Если чего-то не знаю, скажу об этом.'
    if re.fullmatch(r'(?:большое )?(?:спасибо(?: большое)?|благодарю|спасибки|понятно спасибо|все понятно|ок|окей|понятно)', value):
        return 'Пожалуйста! Если появится вопрос — спрашивайте. Можем продолжить с того места, где остановились.'
    if re.fullmatch(r'(?:а )?как (?:у тебя )?дела(?: ская)?', value):
        return 'Я на связи и готова помочь! Что хотите узнать о домашнем интернете?'
    return None


def connection_technology_reply(text):
    """Explain technology without inferring a property's last-mile medium."""
    value = text.casefold().replace('ё', 'е')
    optical = re.search(r'оптоволок|оптик|волокон|\b(?:fiber|fibre|ftth|pon|gpon)\b', value)
    ethernet = re.search(r'\bethernet\b|эзернет|вит(?:ая|ой|ую) пар', value)
    if not optical and not ethernet:
        return None
    # Questions about device ports/cables are ordinary equipment consultations.
    if re.search(r'роутер|маршрутизатор|порт|кабель (?:купить|выбрать|заменить)', value) and not re.search(r'тариф|дом|подключен|провайдер', value):
        return None
    if optical and ethernet:
        return ('Оптоволокно и Ethernet могут использоваться на разных участках одной сети. '
            'По тарифу и статусу дома я не могу определить, какой кабель заведут в квартиру. Это нужно уточнить у специалиста SkyNet по вашему адресу.')
    if optical:
        return ('Понимаю, вам важно оптоволокно до квартиры. Тариф сам по себе не подтверждает технологию подключения по адресу. '
            'У меня нет проверенных данных об этом участке сети — нужно уточнить у специалиста SkyNet.')
    return ('Ethernet — способ передачи данных, часто по кабелю «витая пара»; оптоволокно тоже может использоваться на других участках сети. '
        'По тарифу и статусу дома нельзя определить, какой кабель заведут именно в квартиру. Технологию подключения по адресу нужно уточнить у специалиста SkyNet; можем продолжить подбор.')


def step_input(text, state):
    """Only unambiguous answers may advance a workflow; questions never become addresses/models."""
    value = text.lower().strip()
    if '?' in value or re.search(r'\b(?:почему|зачем|как|кто|что|сколько|какой|какая|какие|чем|объясни|расскажи|подскажи)\b', value):
        return False
    stage = state.get('stage', 'welcome')
    if stage == 'address':
        if re.search(r'роутер|маршрутизатор|мбит|тариф|руб|цен|гигабит', value):
            return False
        if re.search(r'\d', value):
            return True
        from . import addresses
        return bool(addresses.suggestions(value, state.get('housing', 'flat')))
    if stage == 'router':
        return bool(re.fullmatch(r'(?:не знаю(?: модель)?|роутера нет|нет роутера|свой роутер)', value)
                    or re.fullmatch(r'[a-zа-я][a-zа-я\d ._/-]{1,75}', value) and re.search(r'\d', value)
                    and not re.search(r'цен|руб|стоит|дорог|дешев|стен|комнат|лучше|хуже|мбит|скорост', value))
    if stage == 'needs':
        return bool(re.search(r'семь[яе]|нас\s*\d|\d\s*человек|живу один|один человек|созвон|смотр\w* (?:видео|фильм)|игра\w*|большие загрузки|тяжелые файлы|тяжёлые файлы', value))
    return False


def safe_context(state):
    # No address, contact, OTP or transcript. Only categorical workflow facts.
    result = {key: state[key] for key in ('stage', 'housing', 'needs') if key in state}
    if state.get('_discussion_topic') in ('coverage', 'router', 'tariff', 'connection'):
        result['discussion_topic'] = state['_discussion_topic']
    for key in ('tariff', 'equipment'):
        if state.get(key):
            result[key] = {field: state[key][field] for field in ('key', 'name', 'price', 'speed') if field in state[key]}
    if state.get('router'):
        result['router'] = {key: state['router'].get(key) for key in ('limit', 'weak')}
    return result


def topic_for(text):
    if re.search(r'стен|покрыти|слаб\w* сигнал|дальн\w* комнат|mesh', text, re.I):
        return 'coverage'
    if re.search(r'роутер|маршрутизатор|wi.?fi|вай.?фай', text, re.I):
        return 'router'
    if re.search(r'тариф|акци|мбит|гигабит|скорост', text, re.I):
        return 'tariff'
    if re.search(r'подключ|адрес', text, re.I):
        return 'connection'
    return None


def fallback(question, facts, context):
    """Useful bounded answers when generation is unavailable; never fabricate catalogue facts."""
    identity = company_reply(question)
    if identity:
        return identity
    response = _domain_fallback(question, facts, context)
    return COMPANY_REPLY + ' ' + response if company_question(question) else response


def _domain_fallback(question, facts, context):
    value = question.lower()
    if re.search(r'не\s*(?:понимаю|понял|поняла|понятно)|объясни|поясни', value) and context.get('stage') == 'needs':
        return 'Давайте проще. Мы выбираем скорость под вашу нагрузку: сколько человек одновременно смотрят видео, созваниваются или скачивают файлы. Самый быстрый тариф нужен не всем. Можно начать с количества людей и привычных задач; кнопки ниже — лишь готовые примеры.'
    if re.search(r'маршрутизатор', value) and re.search(r'роутер|это|такое', value):
        return 'Да, маршрутизатор и роутер — названия одного устройства. Оно распределяет интернет между устройствами по кабелю и Wi-Fi.'
    if re.search(r'стен|слаб\w* (?:сигнал|wi)|покрыти|дальн\w* комнат', value):
        return 'Понимаю: хочется, чтобы Wi-Fi уверенно работал во всех комнатах. Высокая цена роутера сама по себе этого не гарантирует. Важны материал стен, планировка и расположение устройства; иногда помогает Mesh из нескольких точек. Смена тарифа сама по себе покрытие не улучшит. Без этих деталей не буду советовать дорогой комплект.'
    if re.search(r'дешев|дорог|бюджет|цен|стоит', value):
        housing = context.get('housing', 'flat')
        equipment = bool(re.search(r'роутер|маршрутизатор|комплект|mesh', value) or context.get('discussion_topic') in ('router', 'coverage') and not re.search(r'тариф|мбит|гигабит', value))
        rows = [row for row in facts if ('speed' not in row if equipment else row.get('housing') == housing) and isinstance(row.get('price'), (int, float))]
        rows.sort(key=lambda row: row['price'])
        if rows:
            row = rows[0]
            unit = ' ₽ однократно' if equipment else ' ₽/мес.'
            return 'Давайте сравним по цене и задачам. В сохранённом каталоге ' + row['name'] + ' — ' + str(row['price']) + unit + ' Это не значит, что он подходит именно вам: нужно учесть ' + ('покрытие и возможности устройств.' if equipment else 'условия акции и доступность по адресу.')
    if re.search(r'роутер|маршрутизатор|wi.?fi|вай.?фай|скорост|мбит|гигабит', value):
        return 'Скорость тарифа, возможности роутера и покрытие Wi-Fi связаны, но отвечают за разное. Тариф задаёт предел подключения, а слабый сигнал в комнате может быть связан с расстоянием, стенами и помехами. Напишите, что именно хочется улучшить — скорость загрузки или сигнал в комнатах.'
    return 'Хочу правильно вас понять. Вы спрашиваете об условиях тарифа, подключении дома или работе Wi-Fi? Уточните, что важно, — продолжим с учётом вашего выбора.'
