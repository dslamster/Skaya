"""Read-only importer for explicitly supported public SkyNet catalogue pages."""
from html.parser import HTMLParser
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

from .catalogue import TARIFFS, EQUIPMENT

ORIGIN = 'https://skynet.ru'
PAGES = {'flat': ORIGIN + '/internet/', 'house': ORIGIN + '/internet-v-chastnyj-dom/',
         'promo': ORIGIN + '/internet/promo-2/'}
PAGES.update({entry['key']: entry['source'] for entry in TARIFFS if entry['housing'] == 'flat'})


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.hostname != 'skynet.ru' or target.port not in (None, 443):
            raise SourceError('Redirect outside official HTTPS site')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url):
    if url not in PAGES.values():
        raise SourceError('Unsupported source')
    request = Request(url, headers={'User-Agent': 'SkayaCatalogue/1.0 (+https://skynet.dwashaga.ru)', 'Accept-Encoding': 'identity'})
    with build_opener(OfficialRedirect()).open(request, timeout=3) as response:
        if response.status != 200 or 'text/html' not in response.headers.get('Content-Type', ''):
            raise SourceError('Expected official HTML')
        # SSR hydration after the footer is large and not used. Read complete rendered markup only.
        data = bytearray()
        marker = b'<script id="vite-plugin-ssr_pageContext"'
        while len(data) <= 1500000:
            chunk = response.read(32768)
            if not chunk:
                break
            data.extend(chunk)
            if marker in data:
                data = data.split(marker)[0]
                break
        if len(data) > 1500000 or b'</footer>' not in data:
            raise SourceError('Incomplete rendered catalogue')
        text = data.decode('utf-8')
        if '\ufffd' in text:
            raise SourceError('Invalid source encoding')
        return text


def one_number(values, label):
    if not values or any(not re.fullmatch(r'\d[\d\s]*', value) for value in values):
        raise SourceError('Invalid ' + label)
    numbers = {int(re.sub(r'\s', '', value)) for value in values}
    if len(numbers) != 1 or not 1 <= next(iter(numbers)) <= 1000000:
        raise SourceError('Missing or ambiguous ' + label)
    return numbers.pop()


def card(root, path, predicate):
    found = []
    for link in root.nodes(lambda n: n.tag == 'a' and n.attrs.get('href', '').rstrip('/') == path.rstrip('/')):
        node = link.parent
        while node is not None:
            if predicate(node):
                found.append(node.text())
                break
            node = node.parent
    if not found or len(set(found)) != 1:
        raise SourceError('Missing or inconsistent source card: ' + path)
    return found[0]


def rubles(text):
    return re.findall(r'(?<![\w])(\d[\d\s]*?)\s*(?:руб\b|₽)', text)


def parse_catalogue(pages, checked_at):
    if set(pages) != set(PAGES):
        raise SourceError('Some required source pages are missing')
    docs = {key: Document(html).root for key, html in pages.items()}
    entries, warnings = [], []
    for original in TARIFFS:
        item = {**original, 'snapshot_date': checked_at[:10], 'checked_at': checked_at}
        key = item['key']
        if item['housing'] == 'flat':
            root = docs[key]
            item['price'] = one_number([n.text() for n in root.nodes(lambda n: n.attrs.get('itemprop') == 'price')], key + ' price')
            offer = ' '.join(n.text() for n in root.nodes(lambda n: n.attrs.get('itemprop') == 'offers'))
            speeds = re.findall(r'(\d+)\s*Мбит\s*(?:сек|/с)', offer)
            if key.startswith('want-'):
                item['speed'] = one_number(speeds, key + ' speed')
                if item['speed'] != original['speed']:
                    raise SourceError('Tariff identity/speed changed: ' + key)
                terms = [n.text() for n in root.nodes(lambda n: n.tag == 'li') if 'активации тарифа' in n.text() or 'Тариф доступен для подключения' in n.text() or 'новых абонентов' in n.text() or 'не суммируется' in n.text()]
                text = ' '.join(terms)
                item['activation'] = one_number(re.findall(r'на счет\s+(\d[\d\s]*)\s+руб', text), key + ' activation')
                dates = set(re.findall(r'по\s+(\d{2}\.\d{2}\.\d{4})', text))
                if len(dates) != 1 or 'ограниченному списку адресов' not in text:
                    raise SourceError('Promotion conditions changed: ' + key)
                item['promo_until'] = datetime.strptime(dates.pop(), '%d.%m.%Y').date().isoformat()
                item['terms'] = text + ' Цена после акции не установлена; требуется уточнение.'
                path = urlsplit(item['source']).path
                flat_card = card(docs['flat'], path, lambda n: 'sk-block' in n.attrs.get('class', '').split())
                promo_card = card(docs['promo'], path, lambda n: 'sk-rich-text' in n.attrs.get('class', '').split())
                for overview in [flat_card, promo_card]:
                    if one_number(rubles(overview), key + ' overview price') != item['price']:
                        raise SourceError('Conflicting promotional prices: ' + key)
                item['source_evidence'] = text
            else:
                sections = [n.text() for n in root.nodes(lambda n: n.tag == 'section') if 'Абонементы помогут' in n.text()]
                if not sections or 'в зависимости от адреса' not in sections[0]:
                    raise SourceError('Standard tariff conditions missing')
                plans = re.findall(r'(\d+)\s+дней\s+(\d+)\s+руб\s+мес\s+разовый платеж\s*[—–-]\s*(\d+)', sections[0])
                if len(plans) != 3:
                    raise SourceError('Standard subscriptions changed')
                item['subscriptions'] = [{'days': int(d), 'monthly': int(p), 'payment': int(total)} for d, p, total in plans]
                item['terms'] = f"На подробной странице — {item['price']} ₽ за месяц; " + '; '.join(f'{d} дней по {p} ₽/мес., платёж {total} ₽' for d, p, total in plans) + '. Скорость зависит от адреса и Ethernet/PON; 250 Мбит/с — только учебная группа. Обзорные цены «от» не заменяют эти условия.'
                warnings.append('standard-250: обзорные цены «от» и подробная страница различаются; опубликованы условия подробной страницы, скорость группы остаётся учебной.')
                item['source_evidence'] = sections[0].split('Бесплатно к тарифу')[0]
        else:
            path = '/internet-v-chastnyj-dom/tarif-internet-' + ('country-pro/' if key == 'country-pro' else 'country/')
            text = card(docs['house'], path, lambda n: 'sk-block' in n.attrs.get('class', '').split())
            item['price'] = one_number(rubles(text), key + ' price')
            item['speed'] = one_number(re.findall(r'(\d+)\s+Мбит\s+сек', text), key + ' speed')
            paragraphs = [n.text() for n in docs['house'].nodes(lambda n: n.tag == 'p') if 'Стоимость подключения к сети' in n.text()]
            if len(set(paragraphs)) != 1:
                raise SourceError('House connection conditions missing')
            item['terms'] = 'Цена от указанной суммы. ' + paragraphs[0] + ' Скидка и её срок требуют уточнения.'
            item['source_evidence'] = text + ' ' + paragraphs[0]
        if not 50 <= item['price'] <= 100000:
            raise SourceError('Price outside supported range')
        entries.append(item)
    for original, path in zip(EQUIPMENT, ['/internet/oborudovanie/Cudy-WR3000/', '/internet/oborudovanie/mesh-tp-link-deco-m4-3/']):
        text = card(docs['flat'], path, lambda n: 'sk-block' in n.attrs.get('class', '').split())
        price = one_number(rubles(text), original['key'] + ' equipment price')
        entries.append({**original, 'price': price, 'snapshot_date': checked_at[:10], 'checked_at': checked_at, 'source_evidence': text})
    sources = [{'url': PAGES[key], 'sha256': hashlib.sha256(html.encode()).hexdigest(), 'checked_at': checked_at} for key, html in pages.items()]
    return entries, sources, warnings


def collect(checked_at):
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = dict(zip(PAGES, pool.map(fetch_page, PAGES.values())))
    return parse_catalogue(pages, checked_at)


class SourceError(ValueError):
    pass


class Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children = []

    def nodes(self, predicate):
        if predicate(self):
            yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.nodes(predicate)

    def text(self):
        if self.tag in ('script', 'style', 'noscript'):
            return ''
        return re.sub(r'\s+', ' ', ' '.join(child.text() if isinstance(child, Node) else child for child in self.children)).strip()


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.current = self.root
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'):
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node.parent is not None:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        self.current.children.append(data)
