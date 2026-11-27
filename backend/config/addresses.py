"""Same public directory as SkyNet's form. Read-only GET; no orders or SMS calls."""
import hashlib
import json
import re
import http.client
import ssl

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import AddressCache, DemoAddress, CatalogueEntry

SOURCE = 'https://skynet.ru/data/addresses.json'
_cached = ('', {}, [])
INDEX_VERSION = 'official-form-v3'


def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError('Invalid directory')
    width, streets, homes = payload.get('streets_max_length'), payload.get('streets'), payload.get('homes')
    if not isinstance(width, int) or not 10 <= width <= 1000 or not isinstance(streets, str) or not isinstance(homes, list):
        raise ValueError('Unsupported directory format')
    if len(streets) != width * len(homes) or not 1 <= len(homes) <= 20000:
        raise ValueError('Incomplete directory')
    for group in homes:
        if not isinstance(group, list) or len(group) > 5000:
            raise ValueError('Invalid home group')
        for home in group:
            if not isinstance(home, dict) or type(home.get('id')) is not int or not isinstance(home.get('t'), str) or type(home.get('s')) is not int or home['s'] not in (0, 1, 2, 3):
                raise ValueError('Unknown home status/format')
            if type(home.get('ir')) is not bool or type(home.get('ipa')) is not bool:
                raise ValueError('Missing residential/populated-area flags')
    return payload


def fetch_directory():
    data = bytearray()
    connection = http.client.HTTPSConnection('skynet.ru', timeout=5, context=ssl.create_default_context())
    try:
        connection.request('GET', '/data/addresses.json', headers={'User-Agent': 'SkayaAddressCheck/1.0', 'Accept': 'application/json', 'Connection': 'keep-alive'})
        response = connection.getresponse()
        if response.status != 200 or 'application/json' not in response.getheader('Content-Type', ''):
            raise ValueError('Unexpected directory response')
        while part := response.read(65536):
            data.extend(part)
            if len(data) > 10000000:
                raise ValueError('Directory too large')
    finally:
        connection.close()
    return validate(json.loads(data))


def install(payload):
    validate(payload)
    checksum = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    with transaction.atomic():
        AddressCache.objects.update_or_create(pk=1, defaults={'payload': payload, 'checksum': checksum,
            'checked_at': timezone.now(), 'last_attempt_date': timezone.localdate(), 'status': 'ready'})


def refresh(force=False):
    if not force and not settings.SKAYA_ADDRESS_LIVE_ENABLED:
        return
    with transaction.atomic():
        AddressCache.objects.get_or_create(pk=1)
        row = AddressCache.objects.select_for_update().get(pk=1)
        if not force and row.last_attempt_date == timezone.localdate():
            return
        row.last_attempt_date, row.status = timezone.localdate(), 'refreshing'
        row.save(update_fields=['last_attempt_date', 'status'])
    try:
        payload = fetch_directory()
    except Exception:
        AddressCache.objects.filter(pk=1).update(status='failed')
        return
    install(payload)


def normalized(value):
    value = value.lower().replace('ё', 'е')
    value = re.sub(r'\b(?:санкт[\s-]*петербург|спб)\b', '', value)
    value = re.sub(r'\([^)]*(?:р-н|район)[^)]*\)', '', value)
    value = re.sub(r'(?<=\d)\s*/\s*(?=\d)', ' к ', value)
    value = re.sub(r'\b(?:корпус|корп)\b\.?', ' к ', value)
    tokens = re.findall(r'\d+|[а-яa-z]+', value)
    ignored = {'ул', 'улица', 'пр', 'кт', 'проспект', 'просп', 'пер', 'переулок', 'дорога', 'дом', 'д', 'лит', 'литера', 'г', 'город', 'пос', 'поселок'}
    words = sorted(t for t in tokens if not t.isdigit() and t not in ignored)
    numbers = [t for t in tokens if t.isdigit()]
    return ' '.join(words) + '|' + ','.join(numbers)


def street_type(value):
    for kind, pattern in [('улица', r'ул(?:ица)?'), ('проспект', r'пр(?:[ -]?кт|осп(?:ект)?)?'),
                          ('переулок', r'пер(?:еулок)?'), ('дорога', r'дорога'), ('проезд', r'проезд')]:
        if re.search(r'(?<!\w)(?:' + pattern + r')(?!\w)', value.lower()):
            return kind
    return None


def records(row):
    global _cached
    cache_key = INDEX_VERSION + row.checksum
    if _cached[0] == cache_key and row.checksum:
        return _cached[1], _cached[2]
    payload = validate(row.payload)
    width, index, result = payload['streets_max_length'], {}, []
    for i, homes in enumerate(payload['homes']):
        street = payload['streets'][i * width:(i + 1) * width].strip()
        for home in homes:
            # A whole populated area does not confirm availability at an individual house.
            if home.get('ipa') or not re.search(r'\d', home['t']):
                continue
            # Official OrderAddress maps BOTH New(1) and Planned(2) to waiting.
            status = 'business_only' if not home['ir'] else {3: 'connected', 2: 'waiting', 1: 'waiting', 0: 'unknown'}[home['s']]
            record = {'name': street + ' ' + home['t'], 'status': status,
                      'home_id': home['id'], 'status_code': home['s'], 'street_type': street_type(street)}
            index.setdefault(normalized(record['name']), []).append(record)
            result.append(record)
    _cached = (cache_key, index, result)
    return index, result


def check(value, housing):
    if settings.SKAYA_ADDRESS_LIVE_ENABLED:
        refresh()
        row = AddressCache.objects.filter(pk=1).first()
        if row and row.checked_at and row.payload:
            index, _ = records(row)
            matches = index.get(normalized(value), [])
            requested_type = street_type(value)
            if requested_type:
                matches = [item for item in matches if item['street_type'] == requested_type]
            if len(matches) > 1:
                return {'name': value, 'status': 'unknown', 'source': 'unknown', 'tariff_keys': [], 'reason': 'ambiguous'}
            if len(matches) == 1:
                record = matches[0]
                keys = [entry.key for entry in CatalogueEntry.objects.all() if entry.data.get('housing') == housing]
                return {**record, 'source': 'official', 'source_url': SOURCE, 'checked_at': timezone.localtime(row.checked_at).isoformat(),
                    'stale': row.status == 'failed' or timezone.localtime(row.checked_at).date() != timezone.localdate(),
                    'tariff_keys': keys if record['status'] == 'connected' else [], 'tariff_eligibility': 'unverified'}
    candidates = DemoAddress.objects.filter(housing=housing)
    matches = [item for item in candidates if normalized(item.name) == normalized(value)]
    if len(matches) == 1:
        item = matches[0]
        return {'name': item.name, 'status': item.status, 'source': 'demo', 'tariff_keys': item.tariff_keys}
    return {'name': value, 'status': 'unknown', 'source': 'unknown', 'tariff_keys': []}


def suggestions(query, housing):
    if not isinstance(query, str) or not 3 <= len(query) <= 200:
        return []
    row = AddressCache.objects.filter(pk=1).first()
    if not row or not row.checked_at or not settings.SKAYA_ADDRESS_LIVE_ENABLED:
        return []
    _, items = records(row)
    words = re.findall(r'[а-яa-z]+|\d+', query.lower().replace('ё', 'е'))
    words = [word for word in words if word not in ('ул', 'улица', 'пр', 'дом', 'д', 'к')]
    return [{'name': item['name'], 'source': 'official'} for item in items if all(word in item['name'].lower().replace('ё', 'е') for word in words)][:8]
