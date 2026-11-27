const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  const target = process.env.SKAYA_TEST_URL || 'http://127.0.0.1:5173/';
  const directory = path.resolve(__dirname, '../../local-data/ui-check');
  fs.mkdirSync(directory, {recursive: true});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(target, {waitUntil: 'domcontentloaded'});
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await page.getByRole('button', {name: /Подключить интернет/}).click();
    await page.getByRole('button', {name: 'Квартира', exact: true}).click();
    await page.getByRole('button', {name: /Есенина улица 1 к 2/}).click();
    await page.getByRole('button', {name: /Семья, несколько устройств/}).click();
    await page.getByRole('button', {name: 'Выбрать 1000 Мбит/с'}).waitFor();
    await page.screenshot({path: path.join(directory, 'mvp-tariffs.png')});
    await page.getByRole('button', {name: 'Выбрать 1000 Мбит/с'}).click();
    await page.getByLabel('Модель вашего роутера').fill('TP-Link TL-WR841N');
    await page.getByLabel('В дальних комнатах слабый Wi-Fi').check();
    await page.getByRole('button', {name: 'Проверить роутер', exact: true}).click();
    await page.getByText('Слабый сигнал в дальних комнатах', {exact: false}).waitFor();
    await page.screenshot({path: path.join(directory, 'mvp-router.png')});
    await page.locator('.equipment-card').filter({hasText: 'TP-Link Deco M4'}).getByRole('button').click();
    await page.getByLabel('Телефон для связи').fill('+7 900 000 00 00');
    await page.getByRole('button', {name: 'Получить демо-код'}).click();
    await page.locator('.demo-code').waitFor({state: 'visible'});
    const code = await page.locator('.demo-code strong').innerText();
    if (!/^\d{6}$/.test(code)) throw new Error('Demo code is missing beside the input');
    await page.screenshot({path: path.join(directory, 'mvp-demo-code.png')});
    await page.getByLabel('Код подтверждения', {exact: true}).fill(code);
    await page.getByRole('button', {name: 'Подтвердить номер'}).click();
    const save = page.getByRole('button', {name: 'Сохранить тестовую заявку'});
    if (!await save.isDisabled()) throw new Error('Consent was not enforced');
    await page.locator('.contact-form .check-row input').check();
    await save.click();
    await page.getByRole('heading', {name: 'Тестовая заявка сохранена'}).waitFor();
    await page.screenshot({path: path.join(directory, 'mvp-success.png')});
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await page.getByRole('heading', {name: 'Тестовая заявка сохранена'}).waitFor();
    if (errors.length) throw new Error(errors.join('\n'));
    console.log('PASS: address -> needs -> tariff -> router/coverage -> Mesh -> demo OTP -> consent -> DB application -> reload');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
