import hashlib
import json
import re
import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .catalogue import CONSENT_URL, SNAPSHOT_DATE, normalize_address
from .models import Application, CatalogueEntry, MailDelivery
from . import mailing, mcp_config
from .catalogue_sync import info as catalogue_info
from . import addresses, moderation


class InputError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def say(conversation, text, **extra):
    conversation.messages.append(moderation.message({'role': 'assistant', 'text': text, **extra}))


def available(state):
    keys = state.get('address', {}).get('tariff_keys', [])
    today = timezone.localdate().isoformat()
    return [entry.data for entry in CatalogueEntry.objects.filter(key__in=keys)
            if entry.data.get('housing') == state.get('housing')
            and (not entry.data.get('promo_until') or entry.data['promo_until'] >= today)]


def same_terms(left, right):
    ignored = {'snapshot_date', 'checked_at', 'source_evidence'}
    return {k: v for k, v in left.items() if k not in ignored} == {k: v for k, v in right.items() if k not in ignored}


def application_snapshot(state):
    snapshot = {key: state.get(key) for key in ('housing', 'address', 'needs', 'tariff', 'router', 'equipment', 'phone')}
    if state.get('contact_channel', 'phone') == 'email':
        snapshot.update(email=state['email'], contact_channel='email')
    return snapshot


def public_state(conversation):
    state = {key: value for key, value in conversation.state.items() if not key.startswith('_')}
    messages = conversation.messages
    if state.get('address', {}).get('source') == 'demo':
        state = {'housing': state.get('housing', 'flat'), 'stage': 'address'}
        messages = [{'role': 'assistant', 'text': 'Проверим адрес заново по актуальным данным. Введите улицу и номер дома.'}]
    elif state.get('address_candidates'):
        state['address_candidates'] = [item for item in state['address_candidates'] if item.get('source') == 'official']
    state['stage'] = state.get('stage', 'welcome')
    channel = state.get('contact_channel', 'phone')
    state['verified'] = bool(conversation.state.get('_verified_' + channel))
    state['retry_after'] = max(0, int(conversation.state.get('_sent_at', 0) + 60 - time.time()))
    return {'state': moderation.display(state), 'messages': [moderation.message(item) for item in messages], 'revision': conversation.revision,
            'addresses': [],
            'consent_url': CONSENT_URL, 'snapshot_date': SNAPSHOT_DATE, 'sms_mode': 'demo',
            'email_available': mailing.enabled(), 'manager_mail_available': bool(settings.SKAYA_MANAGER_EMAIL),
            'mail_sandbox': settings.DEBUG and settings.EMAIL_HOST in ('127.0.0.1', 'localhost') and settings.EMAIL_PORT == 1025,
            'mail_status': mailing.statuses(conversation), 'catalogue': catalogue_info(),
            'address_live_enabled': settings.SKAYA_ADDRESS_LIVE_ENABLED,
            'mcp_available': mcp_config.enabled() and mailing.enabled()}


def apply(conversation, action, data):
    state = conversation.state
    stage = state.get('stage', 'welcome')
    if state.get('address', {}).get('source') == 'demo' and action not in ('housing', 'edit-address', 'address', 'mcp-intro', 'mcp-access'):
        conversation.state = {'housing': state.get('housing', 'flat'), 'stage': 'address'}
        say(conversation, 'Проверим адрес заново по актуальным данным. Введите улицу и номер дома.')
        return
    value = data.get('value', '')
    if not isinstance(value, str) or len(value) > 2000:
        raise InputError('Введите текст не длиннее 2000 символов.')
    if moderation.contains(value):
        if action == 'text':
            conversation.messages.append({'role':'user','text':moderation.mask(value.strip())})
            say(conversation, moderation.RESPECT_REPLY, conversational=True, provider='rules')
            return
        raise InputError(moderation.RESPECT_REPLY)
    if action == 'text':
        if not value.strip():
            raise InputError('Напишите сообщение.')
        conversation.messages.append({'role': 'user', 'text': moderation.mask(value.strip())})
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
            say(conversation, 'Где хотите подключить интернет? Проверим возможность подключения по вашему адресу.')
    elif action == 'mcp-intro':
        say(conversation, 'Если захотите вернуться к нашему подбору позже в своём ИИ-агенте, введите email. Пришлю адрес MCP и личный ключ к этому диалогу.', form='mcp')
    elif action == 'mcp-access':
        from .mcp_access import issue
        issue(conversation, value)
        say(conversation, 'Запросила письмо с доступом на указанную почту. Результат отправки показан ниже. Наш текущий подбор сохранён.', form='mcp')
    elif action == 'router-topic':
        state['stage'] = 'router'
        say(conversation, 'Напишите модель роутера или выберите пример ниже. Если сигнал слабый в комнатах, отметьте это отдельно.')
    elif action == 'housing':
        if value not in ('flat', 'house'):
            raise InputError('Выберите квартиру или частный дом.')
        conversation.state = state = {'housing': value, 'stage': 'address'}
        say(conversation, 'Введите улицу и номер дома, затем выберите точный адрес из подсказок.')
    elif action == 'edit-address':
        conversation.state = state = {'housing': state.get('housing', 'flat'), 'stage': 'address'}
        say(conversation, 'Укажите новый адрес. Зависимые условия будут подобраны заново.')
    elif action == 'address':
        if not state.get('housing') or not 3 <= len(value.strip()) <= 200:
            raise InputError('Укажите тип жилья и полный адрес до 200 символов.')
        result, candidates = addresses.interpret(value.strip(), state['housing'])
        if candidates:
            conversation.state = {'housing': state['housing'], 'stage': 'address', 'address_candidates': candidates}
            say(conversation, 'Кажется, в адресе опечатка или не хватает уточнения. Нашла похожие варианты — выберите ваш дом ниже. Статус проверю после выбора.')
            return
        if not re.search(r'\d', value) or len(re.sub(r'[^а-яa-z]', '', value.lower())) < 3:
            conversation.state = {'housing': state['housing'], 'stage': 'address'}
            say(conversation, 'Напишите название улицы и номер дома. Если забыли переключить раскладку, я постараюсь распознать адрес.')
            return
        state.pop('address_candidates', None)
        state.pop('tariff', None)
        state.pop('equipment', None)
        state['address'] = result
        status = state['address']['status']
        official = state['address']['source'] == 'official'
        suffix = ''
        prefix = 'Похоже, раскладка не переключилась. Распознала адрес: ' + result['name'] + '. ' if result.get('input_correction') else ''
        if official:
            if state['address'].get('stale'):
                suffix = ' По сохранённым данным на ' + state['address']['checked_at'][:10] + ': сейчас обновить статус не удалось.'
        if status == 'connected':
            state['stage'] = 'needs'
            say(conversation, prefix + 'Ваш дом подключён. Подберём предварительный вариант: точные условия тарифа и акции по адресу нужно будет подтвердить. Как вы пользуетесь интернетом?' + suffix, status='connected')
        else:
            state['stage'] = 'contact'
            if official:
                text = {'waiting': 'Ваш дом в планах подключения. Точный срок пока не указан. Можно сохранить тестовый запрос на уведомление.',
                    'business_only': 'Подключение по этому адресу для физлица пока не подтверждено. Можно сохранить тестовый запрос на уточнение.',
                    'unavailable': 'Сейчас подключение дома не подтверждено. Информацию о планах нужно уточнить. Можно сохранить тестовый запрос на техническую проверку.',
                    'unknown': 'Пока не удалось подтвердить статус вашего дома. Нужна техническая проверка.'}[status]
            else:
                text = {'waiting': 'В учебном сценарии дом ожидает подключения. Можно оставить тестовый контакт для уведомления; сроков подключения мы не обещаем.',
                    'unavailable': 'В учебном сценарии дом пока не подключён. Можно сохранить запрос на проверку технической возможности.',
                    'unknown': 'Не удалось однозначно найти дом в доступных справочниках. Это не означает, что подключение невозможно. Уточните адрес через подсказки или сохраните тестовый запрос.'}[status]
            say(conversation, prefix + text + suffix, status=status)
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
        if state.get('_otp_failures_total', 0) >= 10:
            raise InputError('Лимит неверных кодов исчерпан. Начните новый диалог.', 429)
        channel = data.get('channel', 'phone')
        if channel not in ('phone', 'email'):
            raise InputError('Выберите телефон или email.')
        if channel == 'email':
            if not mailing.enabled():
                raise InputError('Почтовая отправка пока не настроена. Используйте демо-телефон.')
            value = value.strip()
            if len(value) > 254:
                raise InputError('Email слишком длинный.')
            try:
                validate_email(value)
            except ValidationError:
                raise InputError('Введите корректный email.')
            local, domain = value.rsplit('@', 1)
            contact = local + '@' + domain.lower()
            # Limit one recipient across sessions without storing it in a rate key.
            from .models import RateWindow
            key = salted_hmac('mail-recipient', contact.casefold() + timezone.now().strftime('%Y-%m-%dT%H')).hexdigest()
            row, _ = RateWindow.objects.get_or_create(key=key, defaults={'expires_at': timezone.now() + timedelta(hours=2)})
            row = RateWindow.objects.select_for_update().get(pk=row.pk)
            if row.count >= 5:
                raise InputError('Лимит писем для этого адреса исчерпан. Попробуйте позже.', 429)
            row.count += 1
            row.save(update_fields=['count'])
        else:
            phone = re.sub(r'\D', '', value)
            if len(phone) != 11 or phone[0] not in '78':
                raise InputError('Введите российский телефон: +7 и ещё 10 цифр.')
            contact = '7' + phone[1:]
        now = int(time.time())
        if now - state.get('_sent_at', 0) < 60:
            raise InputError('Повторный код доступен через минуту.', 429)
        if state.get('_send_count', 0) >= 5:
            raise InputError('Лимит кодов для этого диалога исчерпан.', 429)
        code = str(secrets.randbelow(1000000)).zfill(6)
        state.update({channel: contact, 'contact_channel': channel, '_otp_channel': channel, '_otp_contact': contact,
                      '_verified_phone': None, '_verified_email': None})
        state.update(stage='contact', _otp_hash=make_password(code),
                     _otp_expires=now + 300, _sent_at=now, _otp_attempts=0, _send_count=state.get('_send_count', 0) + 1)
        if channel == 'email':
            delivery = MailDelivery.objects.create(conversation=conversation, kind='code', recipient=contact,
                event_key='code:' + secrets.token_hex(16))
            transaction.on_commit(lambda: mailing.deliver(delivery.id, {'code': code}))
            say(conversation, 'Запрошен код на email. Статус отправки показан в форме. Код действует 5 минут.')
        else:
            say(conversation, 'Демонстрационный код: ' + code + '. Настоящее SMS не отправлялось. Код действует 5 минут.', demo_code=code)
    elif action == 'verify-code':
        if state.get('_otp_failures_total', 0) >= 10:
            raise InputError('Лимит неверных кодов исчерпан. Начните новый диалог.', 429)
        if state.get('_otp_attempts', 0) >= 5 or time.time() > state.get('_otp_expires', 0):
            raise InputError('Код истёк или исчерпаны попытки. Запросите новый.')
        state['_otp_attempts'] = state.get('_otp_attempts', 0) + 1
        if not check_password(value, state.get('_otp_hash', '')):
            state['_otp_failures_total'] = state.get('_otp_failures_total', 0) + 1
            # Save failed attempts in the view without rolling them back.
            say(conversation, 'Неверный код. Проверьте цифры и попробуйте ещё раз.')
            return
        channel = state.get('_otp_channel', 'phone')
        if state.get(channel) != state.get('_otp_contact', state.get('phone')):
            raise InputError('Контакт изменён. Запросите новый код.')
        if channel == 'email':
            latest = MailDelivery.objects.filter(conversation=conversation, kind='code').order_by('-created_at').first()
            if not latest or latest.status not in ('accepted', 'unknown', 'sending'):
                raise InputError('Письмо не отправлено. Запросите новый код.')
        state['_verified_' + channel], state['stage'] = state[channel], 'confirm'
        state.pop('_otp_hash', None)
        state['_otp_expires'] = 0
        say(conversation, ('Email подтверждён.' if channel == 'email' else 'Телефон подтверждён в демо-режиме.') + ' Проверьте итог и отметьте согласие, чтобы сохранить тестовую заявку.')
    elif action == 'application':
        channel = state.get('contact_channel', 'phone')
        if data.get('consent') is not True or not state.get('_verified_' + channel) or state['_verified_' + channel] != state.get(channel):
            raise InputError('Подтвердите выбранный контакт и отметьте согласие.')
        if not state.get('address') or (state['address']['status'] == 'connected' and not state.get('tariff')):
            raise InputError('Сначала завершите подбор для адреса.')
        snapshot = application_snapshot(state)
        fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        previous = Application.objects.filter(conversation=conversation).first()
        if previous:
            if previous.fingerprint != fingerprint:
                raise InputError('Заявка с другими условиями уже сохранена. Начните новый диалог.', 409)
            state['stage'], state['application_id'] = 'done', str(previous.id)
            return
        if state.get('tariff') and not any(same_terms(item, state['tariff']) for item in available(state)):
            raise InputError('Условия тарифа изменились или акция завершена. Подберите тариф заново.', 409)
        if state.get('equipment'):
            current = CatalogueEntry.objects.filter(key=state['equipment']['key']).first()
            if not current or not same_terms(current.data, state['equipment']):
                raise InputError('Условия оборудования изменились. Подберите комплект заново.', 409)
        application, created = Application.objects.get_or_create(conversation=conversation,
            defaults={'fingerprint': fingerprint, 'snapshot': {**snapshot, 'consent_url': CONSENT_URL, 'consent_at': timezone.now().isoformat(), 'mode': 'demo'}})
        if application.fingerprint != fingerprint:
            raise InputError('Заявка с другими условиями уже сохранена. Начните новый диалог.', 409)
        state['stage'], state['application_id'] = 'done', str(application.id)
        if created:
            say(conversation, 'Тестовая заявка сохранена в прототипе. Номер: ' + str(application.id)[:8].upper() + '. В SkyNet она не отправлялась.', application_id=str(application.id))
            if channel == 'email':
                delivery = MailDelivery.objects.create(conversation=conversation, kind='receipt', recipient=state['email'], event_key='receipt:' + str(application.id))
                tariff, equipment = state.get('tariff') or {}, state.get('equipment') or {}
                context = {'number': str(application.id)[:8].upper(), 'address': state['address']['name'],
                    'tariff': f"{tariff.get('name', 'Запрос на проверку / уведомление')}" + (f" · {tariff['speed']} Мбит/с · {tariff['price']} ₽/мес." if tariff else ''),
                    'equipment': f"{equipment['name']} · {equipment['price']} ₽ однократно" if equipment else 'Свой роутер',
                    'activation': tariff.get('activation'), 'terms': tariff.get('terms', ''),
                    'address_note': 'Статус дома взят из публичного справочника SkyNet; доступность конкретного тарифа требует подтверждения.' if state['address'].get('source') == 'official' else 'Проверка адреса учебная.',
                    'catalogue_date': tariff.get('snapshot_date', catalogue_info()['snapshot_date'])}
                transaction.on_commit(lambda: mailing.deliver(delivery.id, context))
            if mailing.enabled() and settings.SKAYA_MANAGER_EMAIL:
                recipient = settings.SKAYA_MANAGER_EMAIL
                valid_recipient = True
                try:
                    validate_email(recipient)
                except ValidationError:
                    valid_recipient = False
                manager = MailDelivery.objects.create(conversation=conversation, kind='manager', recipient=recipient if valid_recipient else '',
                    status='pending' if valid_recipient else 'failed', event_key='manager:' + str(application.id))
                tariff, equipment = state.get('tariff') or {}, state.get('equipment') or {}
                manager_context = {'number': str(application.id)[:8].upper(), 'address': state['address']['name'],
                    'tariff': tariff.get('name', 'Запрос на проверку / уведомление') + (f" · {tariff['price']} ₽/мес." if tariff else ''),
                    'equipment': equipment.get('name', 'Свой роутер'), 'activation': tariff.get('activation'),
                    'terms': tariff.get('terms', ''), 'contact': state[channel], 'channel': channel,
                    'address_note': 'Статус дома взят из публичного справочника SkyNet; доступность конкретного тарифа требует подтверждения.' if state['address'].get('source') == 'official' else 'Проверка адреса учебная.',
                    'catalogue_date': tariff.get('snapshot_date', catalogue_info()['snapshot_date'])}
                if valid_recipient:
                    transaction.on_commit(lambda: mailing.deliver(manager.id, manager_context))
    else:
        raise InputError('Неизвестное действие.')
