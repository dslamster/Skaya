const {chromium} = require('playwright-core');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport: {width: 390, height: 844}, reducedMotion: 'reduce'});
    await page.route('https://skynet.ru/**', route => route.fulfill({body: '<html></html>'}));
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/?open');
    await page.getByRole('button', {name: /Подключить интернет/}).click();
    await page.getByRole('button', {name: 'Продолжить эту беседу по MCP в твоём агенте?'}).click();
    await page.getByLabel('Email для доступа').fill(`mcp-ui-${Date.now()}@example.test`);
    await page.getByRole('button', {name: 'Отправить доступ на почту'}).click();
    await page.getByRole('status').filter({hasText: 'Письмо принято почтовым сервером'}).waitFor();
    if ((await page.locator('body').textContent()).includes('skaya_mcp_')) throw Error('Key leaked into page');
    const input = await page.getByLabel('Email для доступа').boundingBox();
    const button = await page.getByRole('button', {name: 'Отправить доступ на почту'}).boundingBox();
    if (button.y < input.y + input.height + 16) throw Error('Email controls overlap');
    await page.screenshot({path: path.resolve(__dirname, '../../local-data/ui-check/mcp-mobile.png')});
    await page.getByRole('button', {name: 'Продолжим здесь'}).click();
    if (await page.getByLabel('Email для доступа').isVisible()) throw Error('MCP form did not close');
    await page.getByRole('button', {name: 'Выбрать тему', exact: true}).click();
    await page.getByRole('heading', {name: 'Чем помочь?'}).waitFor();
    console.log('PASS: native MCP invitation, email form, local SMTP accepted, no key in page, spacing, return to topics');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
