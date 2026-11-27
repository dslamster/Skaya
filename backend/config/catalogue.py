import re

SNAPSHOT_DATE = '2026-11-27'
CONSENT_URL = 'https://skynet.ru/misc/1_Согласие%20ПДН%202025.pdf'


def normalize_address(text):
    text = text.lower().replace('ё', 'е')
    text = re.sub(r'\b(улица|ул|дорога|дом|д|корпус|корп)\b\.?', '', text)
    return re.sub(r'[^а-яa-z0-9]', '', text)


TARIFFS = [
    {'key': 'want-100', 'name': 'Хочу СкайНэт 100', 'speed': 100, 'price': 325,
     'activation': 1300, 'housing': 'flat', 'promo_until': '2026-11-30',
     'source': 'https://skynet.ru/internet/tarify/hochu-skynet-100/'},
    {'key': 'want-400', 'name': 'Хочу СкайНэт 400', 'speed': 400, 'price': 575,
     'activation': 2300, 'housing': 'flat', 'promo_until': '2026-11-30',
     'source': 'https://skynet.ru/internet/tarify/hochu-skynet-400/'},
    {'key': 'want-1000', 'name': 'Хочу СкайНэт 1000', 'speed': 1000, 'price': 540,
     'activation': 1800, 'housing': 'flat', 'promo_until': '2026-11-30',
     'source': 'https://skynet.ru/internet/tarify/hochu-skynet-1000/'},
    {'key': 'country', 'name': 'Кантри', 'speed': 250, 'price': 1400,
     'activation': None, 'housing': 'house', 'source': 'https://skynet.ru/internet-v-chastnyj-dom/'},
    {'key': 'country-pro', 'name': 'Кантри Pro', 'speed': 600, 'price': 1900,
     'activation': None, 'housing': 'house', 'source': 'https://skynet.ru/internet-v-chastnyj-dom/'},
    {'key': 'standard-250', 'name': 'T-250', 'speed': 250, 'price': 850,
     'activation': None, 'housing': 'flat', 'technology': 'PON (учебная группа)',
     'source': 'https://skynet.ru/internet/tarify/tarif-internet-t-100-t-100-pro-t-250/'},
]
for tariff in TARIFFS:
    tariff['snapshot_date'] = SNAPSHOT_DATE
    tariff['terms'] = ('Для новых абонентов, только по разрешённым адресам. Срок подключения по акции — до 30.11.2026. '
                       'Цена после акции не установлена по изученным условиям; требуется уточнение.'
                       if tariff['housing'] == 'flat' else
                       'Цена от указанной суммы; на сайте отмечена скидка 50%, срок и расчёт требуют уточнения. '
                       'Подключение: 1000 ₽ при сроке от 90 дней, 3000 ₽ при месячном тарифе; '
                       'для Выборгского района отдельные условия и подключение 5000 ₽.')
    if tariff['key'] == 'standard-250':
        tariff['terms'] = ('На подробной странице — 850 ₽ за месяц; абонементы: 90 дней по 800 ₽/мес. '
                           'с платежом 2400 ₽, 180 дней по 750 ₽/мес. с платежом 4500 ₽, '
                           '365 дней по 700 ₽/мес. с платежом 8400 ₽. Обзорные страницы содержат '
                           'другие цены «от»; для этой учебной карточки выбран месячный вариант подробной страницы. '
                           'Скорость зависит от технологии; 250 Мбит/с назначены только этой учебной группе.')

# These address groups are fixtures, not a copy of the provider's coverage database.
ADDRESSES = [
    {'name': 'Есенина улица 1 к 2', 'housing': 'flat', 'status': 'connected', 'tariff_keys': ['want-100', 'want-400', 'want-1000']},
    {'name': 'Муринская дорога 8 к 4', 'housing': 'flat', 'status': 'connected', 'tariff_keys': ['want-100', 'want-400']},
    {'name': 'Лодейнопольская улица 7', 'housing': 'flat', 'status': 'waiting', 'tariff_keys': []},
    {'name': 'Учебная улица 99', 'housing': 'flat', 'status': 'unavailable', 'tariff_keys': []},
    {'name': 'Тестовая улица 10', 'housing': 'flat', 'status': 'connected', 'tariff_keys': ['standard-250']},
    {'name': 'Демо-посёлок, Сосновая улица 1', 'housing': 'house', 'status': 'connected', 'tariff_keys': ['country', 'country-pro']},
]

EQUIPMENT = [
    {'key': 'cudy-wr3000', 'name': 'Cudy WR3000', 'price': 3500, 'speed': 1000,
     'description': 'Wi-Fi 6 и гигабитные порты. Скорость Wi-Fi зависит от условий и устройств.',
     'source': 'https://skynet.ru/internet/'},
    {'key': 'deco-m4-3', 'name': 'TP-Link Deco M4, 3 устройства', 'price': 16000, 'speed': 1000,
     'description': 'Mesh-комплект для расширения покрытия. Результат зависит от планировки и расположения устройств.',
     'source': 'https://skynet.ru/internet/'},
]
