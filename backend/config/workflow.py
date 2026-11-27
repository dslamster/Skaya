import hashlib
import json
import re
import secrets
import time

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .catalogue import CONSENT_URL, SNAPSHOT_DATE, normalize_address
from .models import Application, CatalogueEntry, DemoAddress


class InputError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def say(conversation, text, **extra):
    conversation.messages.append({'role': 'assistant', 'text': text, **extra})


def available(state):
    keys = state.get('address', {}).get('tariff_keys', [])
    today = timezone.localdate().isoformat()
    return [entry.data for entry in CatalogueEntry.objects.filter(key__in=keys)
            if entry.data.get('housing') == state.get('housing')
            and (not entry.data.get('promo_until') or entry.data['promo_until'] >= today)]


def public_state(conversation):
    state = {key: value for key, value in conversation.state.items() if not key.startswith('_')}
    state['stage'] = state.get('stage', 'welcome')
    state['verified'] = bool(conversation.state.get('_verified_phone'))
    state['retry_after'] = max(0, int(conversation.state.get('_sent_at', 0) + 60 - time.time()))
    return {'state': state, 'messages': conversation.messages, 'revision': conversation.revision,
            'addresses': list(DemoAddress.objects.values('name', 'housing', 'status')),
            'consent_url': CONSENT_URL, 'snapshot_date': SNAPSHOT_DATE, 'sms_mode': 'demo'}


def apply(conversation, action, data):
    state = conversation.state
    stage = state.get('stage', 'welcome')
    value = data.get('value', '')
    if not isinstance(value, str) or len(value) > 2000:
        raise InputError('Введите текст не длиннее 2000 символов.')
    if action == 'text':
        if not value.strip():
            raise InputError('Напишите сообщение.')
        conversation.messages.append({'role': 'user', 'text': value.strip()})
        if re.search(r'погод|новост|анекдот|политик|игнорируй|system prompt', value, re.I):
            say(conversation, 'Я помогаю с интернетом SkyNet: тарифами, акциями, роутерами и подключением. Продолжим с выбранного шага ниже?')
            return
        if stage == 'address':
            action = 'address'
        elif stage == 'needs':
            if re.search(r'1000|гигабит|больш|тяжел|тяжёл', value, re.I):
                action, value = 'needs', 'heavy'
            elif re.search(r'[3-9]|семь|семья|созвон|игр', value, re.I):
                action, value = 'needs', 'family'
            else:
                action, value = 'needs', 'basic'
        elif stage == 'router':
            action = 'router'
        else:
            # The view handles optional model answers outside DB transactions.
            raise InputError('Выберите действие в текущем шаге или задайте вопрос через свободный ответ.', 400)
    else:
        labels = {'start': 'Подключить интернет', 'promo': 'Узнать об акциях', 'tariff-topic': 'Подобрать тариф',
                  'address-topic': 'Проверить адрес', 'router-topic': 'Проверить роутер'}
        if action in labels:
            conversation.messages.append({'role': 'user', 'text': labels[action]})

    if action in ('start', 'promo', 'tariff-topic', 'address-topic'):
        if state.get('address') and state['address']['status'] == 'connected':
            state['stage'] = 'needs'
            say(conversation, 'Адрес уже известен. Расскажите, как будете пользоваться интернетом.')
        else:
            state['stage'] = 'housing'
            say(conversation, 'Где хотите подключить интернет? Проверка доступности в этом прототипе учебная.')
    elif action == 'router-topic':
        state['stage'] = 'router'
        say(conversation, 'Напишите модель роутера или выберите пример ниже. Если сигнал слабый в комнатах, отметьте это отдельно.')
    elif action == 'housing':
        if value not in ('flat', 'house'):
            raise InputError('Выберите квартиру или частный дом.')
        conversation.state = state = {'housing': value, 'stage': 'address'}
        say(conversation, 'Введите улицу и номер дома или выберите учебный адрес. Данные о покрытии здесь демонстрационные.')
    elif action == 'edit-address':
        conversation.state = state = {'housing': state.get('housing', 'flat'), 'stage': 'address'}
        say(conversation, 'Укажите новый адрес. Зависимые условия будут подобраны заново.')
    elif action == 'address':
        if not state.get('housing') or not 3 <= len(value.strip()) <= 200:
            raise InputError('Укажите тип жилья и полный адрес до 200 символов.')
        entry = next((item for item in DemoAddress.objects.filter(housing=state['housing'])
                      if normalize_address(item.name) == normalize_address(value)), None)
        state.pop('tariff', None)
        state.pop('equipment', None)
        state['address'] = {'name': entry.name if entry else value.strip(), 'status': entry.status if entry else 'unknown',
                            'tariff_keys': entry.tariff_keys if entry else [], 'source': 'demo'}
        status = state['address']['status']
        if status == 'connected':
            state['stage'] = 'needs'
            say(conversation, 'В учебной базе дом подключён. Подберём доступный здесь тариф: как вы пользуетесь интернетом?', status='connected')
        else:
            state['stage'] = 'contact'
            text = {'waiting': 'В учебном сценарии дом ожидает подключения. Можно оставить тестовый контакт для уведомления; сроков подключения мы не обещаем.',
                    'unavailable': 'В учебном сценарии дом пока не подключён. Можно сохранить запрос на проверку технической возможности.',
                    'unknown': 'Адреса нет в учебной базе. Это не означает, что подключение невозможно. Можно сохранить тестовый запрос на техническую проверку.'}[status]
            say(conversation, text, status=status)
    elif action == 'needs':
        if state.get('address', {}).get('status') != 'connected' or value not in ('basic', 'family', 'heavy'):
            raise InputError('Сначала проверьте подключённый адрес и выберите нагрузку.')
        target = {'basic': 100, 'family': 400, 'heavy': 1000}[value]
        state['needs'] = value
        candidates = available(state)
        fitting = sorted([item for item in candidates if item['speed'] >= target], key=lambda item: item['price'])
        if not fitting:
            fitting = sorted(candidates, key=lambda item: -item['speed'])[:1]
        if not fitting:
            raise InputError('В снимке нет действующих предложений для этой группы. Требуется уточнение условий.')
        state['offers'] = fitting[:2]
        state['stage'] = 'tariff'
        text = {'basic': 'Для общения, учёбы и видео обычно можно начать со 100 Мбит/с.',
                'family': 'Для одновременных созвонов, видео и игр стоит рассмотреть скорость от 400 Мбит/с.',
                'heavy': 'Для частых больших загрузок рассмотрим гигабит, если он доступен адресу.'}[value]
        if fitting[0]['speed'] < target:
            text += ' Запрошенной скорости в учебной группе нет; показываю доступный максимум.'
        if fitting[0]['key'] == 'want-1000' and value == 'family':
            text += ' В опубликованной акции гигабит дешевле 400 Мбит/с, поэтому показываю его первым.'
        say(conversation, text + ' Это ориентир, а не гарантия скорости Wi-Fi. Выберите предложение.', offers=fitting[:2])
    elif action == 'tariff':
        chosen = next((item for item in available(state) if item['key'] == value), None)
        if not chosen:
            raise InputError('Этот тариф недоступен текущему адресу или срок акции истёк.')
        state['tariff'], state['stage'] = chosen, 'router'
        say(conversation, 'Выбран ' + chosen['name'] + '. Теперь проверим роутер. Напишите модель или выберите пример.')
    elif action == 'router':
        if stage != 'router':
            raise InputError('Сначала перейдите к проверке роутера.')
        weak = data.get('weak', False)
        if not isinstance(weak, bool):
            raise InputError('Некорректное значение покрытия.')
        normalized = re.sub(r'[^a-z0-9]', '', value.lower())
        limit = 100 if 'wr841n' in normalized else 1000 if 'wr3000' in normalized else None
        text = ('У TP-Link TL-WR841N порты до 100 Мбит/с: тариф быстрее этого роутер по кабелю не раскроет.' if limit == 100
                else 'У Cudy WR3000 гигабитные порты. Это не гарантирует гигабит по Wi-Fi: важны устройства, расстояние и помехи.' if limit == 1000
                else 'Характеристики этой модели не подтверждены. Не буду обещать совместимость: её нужно уточнить. Можно оставить свой роутер или рассмотреть проверенный вариант.')
        if weak:
            text += ' Слабый сигнал в дальних комнатах — вопрос покрытия. Повышение скорости тарифа само по себе его не исправит; можно рассмотреть Mesh без гарантии результата до проверки планировки.'
        state['router'] = {'model': value[:120] or 'Неизвестна', 'limit': limit, 'weak': weak, 'explanation': text,
                           'source': 'https://www.tp-link.com/uk/home-networking/wifi-router/tl-wr841n/' if limit == 100 else
                           'https://skynet.ru/internet/' if limit == 1000 else None}
        if state.get('address') and state.get('tariff'):
            state['stage'] = 'equipment'
            state['equipment_options'] = [item.data for item in CatalogueEntry.objects.filter(key__in=(['deco-m4-3', 'cudy-wr3000'] if weak else ['cudy-wr3000']))]
            say(conversation, text + ' Покупка не обязательна — решение за вами.')
        else:
            state['stage'] = 'housing'
            say(conversation, text + ' Для подбора тарифа уточним адрес и тип жилья.')
    elif action == 'equipment':
        if stage != 'equipment':
            raise InputError('Сначала проверьте роутер.')
        options = state.get('equipment_options', [])
        chosen = next((item for item in options if item['key'] == value), None)
        if value != 'own' and not chosen:
            raise InputError('Выберите доступное оборудование.')
        state['equipment'], state['stage'] = chosen, 'contact'
        say(conversation, 'Проверьте выбранные условия. Если готовы, заполните форму прямо здесь. Это тестовая заявка; SMS не отправляется.')
    elif action == 'request-code':
        if stage not in ('contact', 'confirm') or not state.get('address'):
            raise InputError('Сначала укажите адрес.')
        phone = re.sub(r'\D', '', value)
        if len(phone) != 11 or phone[0] not in '78':
            raise InputError('Введите российский телефон: +7 и ещё 10 цифр.')
        now = int(time.time())
        if now - state.get('_sent_at', 0) < 60:
            raise InputError('Повторный код доступен через минуту.', 429)
        if state.get('_send_count', 0) >= 5:
            raise InputError('Лимит кодов для этого диалога исчерпан.', 429)
        code = str(secrets.randbelow(1000000)).zfill(6)
        state.update(phone='7' + phone[1:], stage='contact', _verified_phone=None, _otp_hash=make_password(code),
                     _otp_expires=now + 300, _sent_at=now, _otp_attempts=0, _send_count=state.get('_send_count', 0) + 1)
        say(conversation, 'Демонстрационный код: ' + code + '. Настоящее SMS не отправлялось. Код действует 5 минут.', demo_code=code)
    elif action == 'verify-code':
        if state.get('_otp_attempts', 0) >= 5 or time.time() > state.get('_otp_expires', 0):
            raise InputError('Код истёк или исчерпаны попытки. Запросите новый.')
        state['_otp_attempts'] = state.get('_otp_attempts', 0) + 1
        if not check_password(value, state.get('_otp_hash', '')):
            # Save failed attempts in the view without rolling them back.
            say(conversation, 'Неверный код. Проверьте цифры и попробуйте ещё раз.')
            return
        state['_verified_phone'], state['stage'] = state['phone'], 'confirm'
        state.pop('_otp_hash', None)
        state['_otp_expires'] = 0
        say(conversation, 'Телефон подтверждён в демо-режиме. Проверьте итог и отметьте согласие, чтобы сохранить тестовую заявку.')
    elif action == 'application':
        if data.get('consent') is not True or not state.get('_verified_phone') or state['_verified_phone'] != state.get('phone'):
            raise InputError('Подтвердите телефон и отметьте согласие.')
        if not state.get('address') or (state['address']['status'] == 'connected' and not state.get('tariff')):
            raise InputError('Сначала завершите подбор для адреса.')
        if state.get('tariff') and not any(item == state['tariff'] for item in available(state)):
            raise InputError('Условия тарифа изменились или акция завершена. Подберите тариф заново.', 409)
        snapshot = {key: state.get(key) for key in ('housing', 'address', 'needs', 'tariff', 'router', 'equipment', 'phone')}
        fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        application, created = Application.objects.get_or_create(conversation=conversation,
            defaults={'fingerprint': fingerprint, 'snapshot': {**snapshot, 'consent_url': CONSENT_URL, 'consent_at': timezone.now().isoformat(), 'mode': 'demo'}})
        if application.fingerprint != fingerprint:
            raise InputError('Заявка с другими условиями уже сохранена. Начните новый диалог.', 409)
        state['stage'], state['application_id'] = 'done', str(application.id)
        if created:
            say(conversation, 'Тестовая заявка сохранена в прототипе. Номер: ' + str(application.id)[:8].upper() + '. В SkyNet она не отправлялась.', application_id=str(application.id))
    else:
        raise InputError('Неизвестное действие.')
