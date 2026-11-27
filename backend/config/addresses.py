"""Same public directory as SkyNet's form. Read-only GET; no orders or SMS calls."""
import hashlib
import json
import re
import http.client
import ssl
from difflib import SequenceMatcher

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
    query = correct_layout(query)
    row = AddressCache.objects.filter(pk=1).first()
    pools = []
    if row and row.checked_at and row.payload and settings.SKAYA_ADDRESS_LIVE_ENABLED:
        index, _ = records(row)
        pools.extend((key, item['name'], 'official') for key, group in index.items() for item in group)
    pools.extend((normalized(item.name), item.name, 'demo') for item in DemoAddress.objects.filter(housing=housing))
    words, numbers = normalized(query).split('|')
    if len(words.replace(' ', '')) < 3:
        return []
    requested_type = street_type(query)
    ranked = []
    scores = {}
    for key, name, source in pools:
        street, home = key.split('|')
        # Never repair a house/corpus number by similarity.
        if numbers and home != numbers and not home.startswith(numbers + ','):
            continue
        if requested_type and street_type(name) != requested_type:
            continue
        if street not in scores:
            scores[street] = 1.0 if all(word in street for word in words.split()) else SequenceMatcher(None, words, street, autojunk=False).ratio()
        score = scores[street]
        if score >= .80:
            ranked.append((score, name, source))
    if any(source == 'official' for _, _, source in ranked):
        ranked = [item for item in ranked if item[2] == 'official']
    result, seen = [], set()
    for score, name, source in sorted(ranked, key=lambda row: (-row[0], row[2] != 'official', row[1])):
        if name in seen:
            continue
        seen.add(name)
        result.append({'name': name, 'source': source, 'match': 'exact' if score == 1 else 'similar'})
        if len(result) == 8:
            break
    return result


_KEYBOARD = str.maketrans("qwertyuiop[]asdfghjkl;'zxcvbnm,.`", 'йцукенгшщзхъфывапролджэячсмитьбюё')


def correct_layout(value):
    """Translate only runs containing Latin letters; preserve numbers and Russian text."""
    value = re.sub(r'\s+', ' ', value.strip()).lower()
    return re.sub(r"[a-z\[\];',.`]+", lambda match: match[0].translate(_KEYBOARD)
                  if re.search(r'[a-z]', match[0]) else match[0], value)


def interpret(value, housing):
    """Only exact directory-backed layout repair is automatic. Fuzzy matches need selection."""
    result = check(value, housing)
    if result['source'] != 'unknown':
        return result, []
    corrected = correct_layout(value)
    if corrected != value.lower().strip():
        repaired = check(corrected, housing)
        if repaired['source'] != 'unknown':
            repaired['input_correction'] = {'original': value, 'recognized': repaired['name']}
            return repaired, []
    return result, suggestions(corrected, housing)
