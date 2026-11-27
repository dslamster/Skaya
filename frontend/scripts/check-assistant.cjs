const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');

(async () => {
  if (!process.env.CHROME_PATH) throw new Error('Set CHROME_PATH');
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  const target = process.env.SKAYA_TEST_URL || 'http://127.0.0.1:5173/';
  const output = path.resolve(__dirname, '../../local-data/ui-check');
  fs.mkdirSync(output, {recursive: true});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(target, {waitUntil: 'domcontentloaded'});
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).waitFor();
    await page.screenshot({path: path.join(output, 'desktop-closed.png')});
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await page.getByRole('heading', {name: 'Привет, я Ская!'}).waitFor();
    await page.waitForTimeout(350);
    await page.screenshot({path: path.join(output, 'desktop-open.png')});
    const dialog = page.getByRole('dialog');
    if (!await dialog.evaluate(node => node.contains(document.activeElement))) throw new Error('Focus not inside chat');
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press('Tab');
      if (!await dialog.evaluate(node => node.contains(document.activeElement))) throw new Error('Focus escaped chat');
    }
    await page.getByRole('button', {name: /Подключить интернет/}).click();
    await page.getByRole('button', {name: 'Квартира', exact: true}).click();
    await page.getByLabel('Ваш вопрос Скае').fill('Какая погода?');
    await page.getByRole('button', {name: 'Отправить сообщение'}).click();
    await page.getByText(/Я помогаю с.*интернетом SkyNet/).waitFor();
    await page.getByLabel('Ваш вопрос Скае').fill('Черновик вопроса');
    await page.getByRole('button', {name: 'Свернуть чат'}).click();
    await page.waitForTimeout(50);
    if (!await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).evaluate(node => node === document.activeElement)) throw new Error('Focus not returned');
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    if (await page.getByLabel('Ваш вопрос Скае').inputValue() !== 'Черновик вопроса') throw new Error('Draft lost');
    console.log('Reopen state', await page.evaluate(() => ({open: document.querySelector('dialog').open, display: getComputedStyle(document.querySelector('dialog')).display, history: document.querySelector('.chat-scroll').scrollTop})));
    await page.screenshot({path: path.join(output, 'reopen-check.png')});
    await page.getByText('Какая погода?', {exact: true}).waitFor();
    await page.keyboard.press('Escape');
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).waitFor();

    const mobile = await browser.newPage({viewport: {width: 390, height: 844}, isMobile: true, deviceScaleFactor: 1, reducedMotion: 'reduce'});
    mobile.on('pageerror', error => errors.push(error.message));
    await mobile.goto(target, {waitUntil: 'domcontentloaded'});
    await mobile.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
    await mobile.getByRole('heading', {name: 'Привет, я Ская!'}).waitFor();
    const dimensions = await mobile.getByRole('dialog').boundingBox();
    if (dimensions.x < 0 || dimensions.x + dimensions.width > 391) throw new Error('Mobile overflow');
    const animations = await mobile.locator('.mascot-float').evaluateAll(nodes => nodes.map(node => getComputedStyle(node).animationName));
    if (animations.some(name => name !== 'none')) throw new Error('Reduced motion not applied');
    await mobile.screenshot({path: path.join(output, 'mobile-open.png')});
    if (errors.length) throw new Error(errors.join('\n'));
    console.log('PASS: welcome, topics, dialog, keyboard trap, Escape, draft/history, mobile, reduced motion');
    console.log('Screenshots: ' + output);
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
