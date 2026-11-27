const {chromium} = require('playwright-core');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport: {width: 390, height: 844}, reducedMotion: 'reduce'});
    await page.route('https://skynet.ru/**', route => route.fulfill({body: '<html></html>'}));
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/?open');
    await page.getByRole('button', {name:/Подключить интернет/}).click();
    await page.getByRole('button', {name:'Квартира',exact:true}).click();
    await page.getByLabel('Адрес подключения', {exact:true}).fill('tctybyf ekbwf 1 r 2');
    await page.getByRole('button', {name:'Проверить адрес',exact:true}).click();
    await page.getByText(/Похоже, раскладка не переключилась/).waitFor();
    let data = await page.evaluate(async () => (await (await fetch('/api/session/')).json()));
    if (data.state.address.name !== 'Есенина улица 1 к 2') throw Error('Incorrect repaired address');
    await page.getByRole('button', {name:'Выбрать тему',exact:true}).click();
    await page.getByRole('button', {name:'Начать новый диалог',exact:true}).click();
    await page.getByRole('button', {name:/Подключить интернет/}).click();
    await page.getByRole('button', {name:'Квартира',exact:true}).click();
    await page.getByLabel('Адрес подключения', {exact:true}).fill('Есенена улица 1 к 2');
    await page.getByRole('button', {name:'Проверить адрес',exact:true}).click();
    await page.getByText(/Кажется, в адресе опечатка/).waitFor();
    data = await page.evaluate(async () => (await (await fetch('/api/session/')).json()));
    if (data.state.stage !== 'address' || data.state.address) throw Error('Typo assigned unconfirmed house');
    await page.screenshot({path: path.resolve(__dirname,'../../local-data/ui-check/address-typo-mobile.png')});
    await page.locator('.address-examples').first().getByRole('button', {name:/Есенина улица 1 к 2/}).click();
    await page.locator('.address-result').waitFor();
    console.log('PASS: layout repaired, typo requires selection, canonical house checked, mobile form');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message);process.exitCode=1;});
