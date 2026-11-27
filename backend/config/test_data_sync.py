from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.db import connections
import threading
from django.utils import timezone

from . import addresses, catalogue_sync
from .catalogue import TARIFFS, EQUIPMENT
from .catalogue_import import SourceError, parse_catalogue, PAGES, rubles, OfficialRedirect
from .models import CatalogueEntry, CatalogueState, CatalogueSnapshot, AddressCache, DemoAddress
from .workflow import same_terms


@override_settings(SKAYA_CATALOGUE_AUTO_REFRESH=True)
class CatalogueSyncTests(TestCase):
    def setUp(self):
        call_command('seed_demo', stdout=StringIO())

    def data(self, price=333):
        rows = [dict(item, snapshot_date=timezone.localdate().isoformat(), checked_at=timezone.localtime().isoformat()) for item in TARIFFS + EQUIPMENT]
        rows[0]['price'] = price
        return rows, [{'url': 'https://skynet.ru/internet/'}], []

    def test_one_daily_refresh_shared_by_requests_and_history(self):
        with patch('config.catalogue_import.collect', return_value=self.data()) as collect:
            catalogue_sync.ensure_catalogue()
            catalogue_sync.ensure_catalogue()
            self.assertEqual(collect.call_count, 1)
        self.assertEqual(CatalogueEntry.objects.get(pk='want-100').data['price'], 333)
        self.assertEqual(CatalogueSnapshot.objects.count(), 2)  # preserved manual baseline + new revision
        self.assertEqual(CatalogueState.objects.get().status, 'ready')
        rows, metadata = catalogue_sync.read_catalogue()
        snapshot = CatalogueState.objects.get().snapshot
        self.assertEqual(rows, snapshot.entries)
        self.assertEqual(metadata['revision'], str(snapshot.id))

    def test_failure_keeps_previous_records_and_does_not_retry_every_question(self):
        before = list(CatalogueEntry.objects.order_by('key').values_list('data', flat=True))
        with patch('config.catalogue_import.collect', side_effect=SourceError('Incomplete source')) as collect:
            catalogue_sync.ensure_catalogue()
            catalogue_sync.ensure_catalogue()
            self.assertEqual(collect.call_count, 1)
        self.assertEqual(before, list(CatalogueEntry.objects.order_by('key').values_list('data', flat=True)))
        self.assertEqual(CatalogueState.objects.get().status, 'failed')
        self.assertTrue(catalogue_sync.info()['stale'])
        self.assertEqual(CatalogueSnapshot.objects.filter(status='failed').count(), 1)

    def test_next_day_retries_and_force_can_retry_today(self):
        with patch('config.catalogue_import.collect', return_value=self.data()) as collect:
            catalogue_sync.ensure_catalogue()
            with patch('config.catalogue_sync.timezone.localdate', return_value=timezone.localdate() + timedelta(days=1)):
                catalogue_sync.ensure_catalogue()
            catalogue_sync.ensure_catalogue(force=True)
        self.assertEqual(collect.call_count, 3)

    def test_failed_publication_is_atomic(self):
        before = CatalogueEntry.objects.get(pk='want-100').data
        with patch('config.catalogue_import.collect', return_value=self.data()), patch('config.catalogue_sync.CatalogueEntry.objects.update_or_create', side_effect=RuntimeError('write failed')):
            with self.assertRaises(RuntimeError):
                catalogue_sync.ensure_catalogue()
        self.assertEqual(CatalogueEntry.objects.get(pk='want-100').data, before)
        self.assertFalse(CatalogueSnapshot.objects.filter(status='published').exists())

    def test_metadata_only_refresh_does_not_invalidate_selection(self):
        self.assertTrue(same_terms({'price': 325, 'snapshot_date': 'old'}, {'price': 325, 'snapshot_date': 'new', 'checked_at': 'now'}))
        self.assertFalse(same_terms({'price': 325}, {'price': 350}))

    def test_seed_does_not_overwrite_published_catalogue(self):
        with patch('config.catalogue_import.collect', return_value=self.data(777)):
            catalogue_sync.ensure_catalogue()
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(CatalogueEntry.objects.get(pk='want-100').data['price'], 777)

    def test_parser_rejects_missing_pages_and_does_not_merge_model_digits_into_price(self):
        with self.assertRaises(SourceError):
            parse_catalogue({}, timezone.localtime().isoformat())
        self.assertEqual(rubles('Cudy WR3000 3500 руб'), ['3500'])
        with self.assertRaises(SourceError):
            OfficialRedirect().redirect_request(None, None, 302, '', {}, 'http://127.0.0.1/private')


def directory():
    street = 'Русановская улица'
    return {'streets_max_length': 40, 'streets': street.ljust(40), 'homes': [[
        {'id': 1, 't': '15 к 1', 's': 3, 'ir': True, 'ipa': False}, {'id': 2, 't': '15 к 2', 's': 2, 'ir': False, 'ipa': False},
        {'id': 3, 't': '14', 's': 1, 'ir': True, 'ipa': False}]]}


@override_settings(SKAYA_CATALOGUE_AUTO_REFRESH=True)
class CatalogueConcurrencyTests(TransactionTestCase):
    def test_parallel_requests_use_one_fetch(self):
        call_command('seed_demo', stdout=StringIO())
        entered, release = threading.Event(), threading.Event()
        failures = []
        def collect(_):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test timeout')
            return TARIFFS + EQUIPMENT, [], []
        def run():
            try:
                catalogue_sync.ensure_catalogue()
            except Exception as error:
                failures.append(type(error).__name__)
            finally:
                connections.close_all()
        with patch('config.catalogue_import.collect', side_effect=collect) as fetch:
            worker = threading.Thread(target=run)
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                catalogue_sync.ensure_catalogue()
            finally:
                release.set()
                worker.join(8)
            self.assertFalse(worker.is_alive())
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(failures, [])


class ParserTests(TestCase):
    def pages(self):
        pages = dict.fromkeys(PAGES, '')
        for item in TARIFFS:
            if item['key'].startswith('want-'):
                path = item['source'].split('skynet.ru')[1]
                pages['flat'] += f'<div class="sk-block"><h2><a href="{path}">{item["name"]}</a></h2>{item["speed"]} Мбит сек {item["price"]} руб мес</div>'
                pages['promo'] += f'<div class="sk-rich-text"><a href="{path}">Подробнее</a>{item["price"]} ₽</div>'
                pages[item['key']] = f'<div itemprop="offers">{item["speed"]} Мбит сек <div itemprop="price">{item["price"]}</div></div><ul><li>Условие активации тарифа — внесение на счет {item["activation"]} руб.</li><li>Тариф доступен для подключения по 30.11.2026 г.</li><li>Только для новых абонентов, по ограниченному списку адресов</li></ul>'
        pages['standard-250'] = '<section><div itemprop="price">850</div>Скорость в зависимости от адреса. Абонементы помогут 90 дней 800 руб мес разовый платеж — 2400 180 дней 750 руб мес разовый платеж — 4500 365 дней 700 руб мес разовый платеж — 8400 Бесплатно к тарифу</section>'
        for key, speed, price in [('country', 250, 1400), ('country-pro', 600, 1900)]:
            pages['house'] += f'<div class="sk-block"><h2><a href="/internet-v-chastnyj-dom/tarif-internet-{key}/">Кантри</a></h2>{speed} Мбит сек от {price} руб мес</div>'
        pages['house'] += '<p>Стоимость подключения к сети СкайНэт составляет 1000 рублей при 90 днях; месячный — 3000 рублей.</p>'
        for item, path in zip(EQUIPMENT, ['/internet/oborudovanie/Cudy-WR3000/', '/internet/oborudovanie/mesh-tp-link-deco-m4-3/']):
            pages['flat'] += f'<div class="sk-block"><a href="{path}">{item["name"]}</a> {item["price"]} руб</div>'
        return pages

    def test_complete_supported_catalogue_is_parsed(self):
        rows, sources, warnings = parse_catalogue(self.pages(), '2026-11-27T21:00:00+03:00')
        self.assertEqual(len(rows), 8)
        self.assertEqual(len(sources), 7)
        self.assertEqual(next(r for r in rows if r['key'] == 'want-100')['activation'], 1300)
        self.assertEqual(next(r for r in rows if r['key'] == 'standard-250')['subscriptions'][0]['payment'], 2400)
        self.assertTrue(warnings)

    def test_conflicting_promotional_prices_fail_closed(self):
        pages = self.pages()
        pages['promo'] = pages['promo'].replace('325 ₽', '999 ₽')
        with self.assertRaises(SourceError):
            parse_catalogue(pages, '2026-11-27T21:00:00+03:00')


@override_settings(SKAYA_ADDRESS_LIVE_ENABLED=True)
class OfficialAddressTests(TestCase):
    def setUp(self):
        call_command('seed_demo', stdout=StringIO())
        addresses.install(directory())

    def test_official_statuses_and_exact_house_without_tariff_claim(self):
        for title, expected in [('Русановская ул., 15/1', 'connected'), ('Русановская улица 15 к 2', 'business_only'), ('Русановская улица 14', 'waiting')]:
            result = addresses.check(title, 'flat')
            self.assertEqual(result['status'], expected)
            self.assertEqual(result['source'], 'official')
            self.assertEqual(result['tariff_eligibility'], 'unverified')

    def test_missing_address_is_not_reported_unavailable(self):
        result = addresses.check('Русановская улица 999', 'flat')
        self.assertEqual(result['status'], 'unknown')
        self.assertEqual(result['source'], 'unknown')

    def test_explicit_wrong_street_type_is_not_silently_accepted(self):
        result = addresses.check('Русановская проспект 15 к 1', 'flat')
        self.assertNotEqual(result['source'], 'official')

    def test_source_failure_uses_last_verified_directory(self):
        AddressCache.objects.update(last_attempt_date=timezone.localdate() - timedelta(days=1))
        with patch('config.addresses.fetch_directory', side_effect=TimeoutError()) as fetch:
            result = addresses.check('Русановская улица 15 к 1', 'flat')
            addresses.check('Русановская улица 14', 'flat')
        self.assertEqual(fetch.call_count, 1)
        self.assertTrue(result['stale'])
        self.assertEqual(result['status'], 'connected')

    def test_no_demo_fallback_when_official_data_unavailable(self):
        AddressCache.objects.all().delete()
        with patch('config.addresses.fetch_directory', side_effect=TimeoutError()):
            result = addresses.check('Альпийский пер., 16', 'flat')
        self.assertEqual(result['source'], 'unknown')
        self.assertEqual(result['status'], 'unknown')
        self.assertEqual(addresses.suggestions('Альпийский 16', 'flat'), [])
        self.assertEqual(DemoAddress.objects.count(), 33)

    def test_invalid_snapshot_never_replaces_good_data(self):
        before = AddressCache.objects.get().checksum
        bad = directory()
        bad['homes'][0][0]['s'] = 99
        with self.assertRaises(ValueError):
            addresses.install(bad)
        self.assertEqual(AddressCache.objects.get().checksum, before)

    def test_ambiguous_match_does_not_select_first_house(self):
        data = directory()
        data['homes'][0].append({'id': 99, 't': '15/1', 's': 1, 'ir': True, 'ipa': False})
        addresses.install(data)
        # Remove demo fixture so an ambiguous official record cannot be confused with it.
        DemoAddress.objects.all().delete()
        self.assertEqual(addresses.check('Русановская улица 15/1', 'flat')['status'], 'unknown')

    def test_suggestions_are_public_records(self):
        results = addresses.suggestions('Русановская 15', 'flat')
        self.assertEqual(len(results), 2)
        self.assertTrue(all(row['source'] == 'official' for row in results))
