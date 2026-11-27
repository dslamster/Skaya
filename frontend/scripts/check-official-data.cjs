const {chromium} = require('playwright-core');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    for (const [address, status] of [['Русановская улица 15 к 1', 'connected'], ['Русановская улица 14', 'waiting'], ['Русановская улица 15 к 2', 'business_only']]) {
      if (status !== 'connected') {
        await page.getByRole('button', {name: 'Выбрать тему', exact: true}).click();
        await page.getByRole('button', {name: 'Начать новый диалог', exact: true}).click();
      }
      await page.getByRole('button', {name: /Подключить интернет/}).click();
      await page.getByRole('button', {name: 'Квартира', exact: true}).click();
      await page.getByLabel('Адрес подключения', {exact: true}).fill(address);
      await page.getByRole('button', {name: address + ' Справочник SkyNet', exact: true}).click();
      await page.locator('.address-result').waitFor();
      const labels = {connected: 'Дом подключён', waiting: 'В планах подключения', business_only: 'Подключение для физлица не подтверждено'};
      if (await page.locator('.address-result-title').innerText() !== labels[status]) throw new Error('Incorrect visible status');
      if (await page.locator('.address-result a').count()) throw new Error('Technical source link exposed in status');
      const state = await page.evaluate(async () => (await (await fetch('/api/session/')).json()));
      if (state.state.address.source !== 'official' || state.state.address.status !== status) throw new Error('Incorrect official status: ' + address);
      if (state.state.address.tariff_eligibility !== 'unverified') throw new Error('Tariff availability overstated');
      if (state.catalogue.status !== 'ready' || state.catalogue.stale) throw new Error('Official catalogue not ready');
      await page.screenshot({path: path.resolve(__dirname, '../../local-data/ui-check/official-' + status + '.png')});
    }
    const base = await page.evaluate(async () => (await (await fetch('/api/session/')).json()));
    await page.setViewportSize({width: 390, height: 760});
    for (const [status, source, stale, label] of [
      ['waiting', 'official', true, 'В планах подключения'],
      ['unavailable', 'demo', false, 'Не подключён и пока не планируется'],
      ['unknown', 'unknown', false, 'Статус подключения не определён'],
    ]) {
      await page.route('**/api/session/', route => route.fulfill({json: {...base, revision: 1, messages: [{role: 'assistant', text: 'Проверили адрес.'}], state: {stage: 'contact', housing: 'flat', address: {name: 'Проверочный адрес 1', status, source, stale, checked_at: '2026-11-26T12:00:00+03:00'}}}}));
      await page.reload();
      await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
      await page.locator('.address-result').waitFor();
      if (await page.locator('.address-result-title').innerText() !== label) throw new Error('Incorrect fallback label');
      const text = await page.locator('.address-result').innerText();
      if (stale && !text.includes('По сохранённым данным')) throw new Error('Stale date hidden');
      if (source === 'demo' && !text.includes('Учебный пример')) throw new Error('Demo presented as official');
      await page.screenshot({path: path.resolve(__dirname, '../../local-data/ui-check/address-status-' + status + '-390.png')});
      await page.unroute('**/api/session/');
    }
    console.log('PASS: real address statuses, visible labels, no source link, stale date, explicit demo and unknown on mobile');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
