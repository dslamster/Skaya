const {chromium} = require('playwright-core');
const {execFileSync} = require('child_process');
const path = require('path');

(async () => {
  const root = path.resolve(__dirname, '../..');
  const recipient = `visitor-${Date.now()}@example.test`;
  const inbox = () => JSON.parse(execFileSync(path.join(root, '.venv/Scripts/python.exe'), [path.join(root, 'scripts/inspect-local-mail.py'), recipient], {encoding: 'utf8'}));
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await page.getByRole('button', {name: /Подключить интернет/}).click();
    await page.getByRole('button', {name: 'Квартира', exact: true}).click();
    await page.getByLabel('Адрес подключения', {exact:true}).fill('Есенина улица 1 к 2');
    await page.getByRole('button', {name:'Проверить адрес',exact:true}).click();
    await page.getByRole('button', {name: /Семья, несколько устройств/}).click();
    await page.getByRole('button', {name: 'Выбрать 1000 Мбит/с'}).click();
    await page.getByLabel('Модель вашего роутера').fill('Cudy WR3000');
    await page.getByRole('button', {name: 'Проверить роутер', exact: true}).click();
    await page.getByRole('button', {name: 'Продолжить со своим роутером'}).click();
    const channels = page.getByRole('group', {name:'Куда отправить код'}).getByRole('button');
    if (await channels.first().innerText() !== 'Email · реальный код' || await channels.first().getAttribute('aria-pressed') !== 'true') throw new Error('Email is not default');
    for (const width of [1440, 390]) {
      await page.setViewportSize({width, height: 1000});
      const buttons = await page.getByRole('group', {name: 'Куда отправить код'}).boundingBox();
      const label = await page.locator('label[for="contact-email"]').boundingBox();
      if (label.y - buttons.y - buttons.height < 16) throw new Error('Channel buttons crowd the field label');
    }
    await page.getByLabel('Email для кода и выбранного комплекта').fill(recipient);
    await page.getByRole('button', {name: 'Отправить код на email'}).click();
    await page.getByText('Письмо принято локальным тестовым ящиком.', {exact: false}).waitFor();
    const {code} = inbox();
    if (!code) throw new Error('No OTP in isolated SMTP sink');
    if ((await page.locator('.message-bubble').allTextContents()).some(text => text.includes(code))) throw new Error('Real email code leaked to chat');
    await page.screenshot({path: path.join(root, 'local-data/ui-check/email-code.png')});
    await page.getByLabel('Код подтверждения', {exact: true}).fill(code);
    await page.getByRole('button', {name: 'Подтвердить email'}).click();
    await page.locator('.contact-form .check-row input').check();
    await page.getByRole('button', {name: 'Сохранить тестовую заявку'}).click();
    await page.getByRole('heading', {name: 'Тестовая заявка сохранена'}).waitFor();
    const before = inbox();
    if (before.count !== 2 || !before.receipt || !before.manager) throw new Error('Missing visitor/manager receipts');
    await page.reload();
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await page.getByRole('heading', {name: 'Тестовая заявка сохранена'}).waitFor();
    if (inbox().count !== before.count) throw new Error('Reload sent duplicate mail');
    await page.setContent(require('fs').readFileSync(path.join(root, 'local-data/ui-check/mail-preview.html'), 'utf8'));
    await page.screenshot({path: path.join(root, 'local-data/ui-check/mail-preview.png'), fullPage: true});
    await page.setViewportSize({width: 390, height: 844});
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('Email overflows narrow screen');
    await page.screenshot({path: path.join(root, 'local-data/ui-check/mail-mobile.png'), fullPage: true});
    console.log('PASS: email OTP through local SMTP, no code leak, branded receipt with embedded mascot, manager copy, no duplicate on reload, narrow email layout');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
