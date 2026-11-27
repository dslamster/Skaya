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
      await page.getByRole('button', {name: address + ' Источник: SkyNet', exact: true}).click();
      await page.locator('.address-source').waitFor();
      const state = await page.evaluate(async () => (await (await fetch('/api/session/')).json()));
      if (state.state.address.source !== 'official' || state.state.address.status !== status) throw new Error('Incorrect official status: ' + address);
      if (state.state.address.tariff_eligibility !== 'unverified') throw new Error('Tariff availability overstated');
      if (state.catalogue.status !== 'ready' || state.catalogue.stale) throw new Error('Official catalogue not ready');
      await page.screenshot({path: path.resolve(__dirname, '../../local-data/ui-check/official-' + status + '.png')});
    }
    console.log('PASS: real cached official catalogue, autocomplete, connected/waiting/business-only statuses, explicit tariff restriction');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
