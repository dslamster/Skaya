const {chromium} = require('playwright-core');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    await page.clock.install();
    await page.route('**/site-config.json', route => route.fulfill({contentType: 'application/json', body: JSON.stringify({primaryUrl: 'https://skynet.ru/', secondaryUrl: 'https://concept.example.test/', primaryLabel: 'Сайт SkyNet', secondaryLabel: 'Новый концепт'})}));
    await page.route('https://concept.example.test/**', route => route.fulfill({contentType: 'text/html', body: '<html lang="ru"><body>Второй концепт</body></html>'}));
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:5173/', {waitUntil: 'domcontentloaded'});
    await page.locator('.launcher .gesture-wave').waitFor();
    if (await page.locator('.launcher-name').count()) throw new Error('Redundant launcher caption is present');
    await page.clock.runFor(5100);
    await page.locator('.launcher .gesture-wink').waitFor();
    await page.clock.runFor(5100);
    await page.locator('.launcher .gesture-wave').waitFor();
    await page.getByRole('button', {name: 'Скрыть приветствие'}).click();
    await page.mouse.move(500, 50);
    if (await page.locator('.hello-note').count()) throw new Error('Greeting was not dismissed');
    await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).hover();
    await page.locator('.hello-note').waitFor();
    await page.locator('.launcher .gesture-wave').waitFor();
    await page.getByRole('button', {name: 'Новый концепт', exact: true}).click();
    await page.waitForFunction(() => document.querySelector('iframe').src === 'https://concept.example.test/');
    if (await page.locator('.demo-label').count()) throw new Error('Old demo badge is still present');
    console.log('PASS: alternating 5-second gestures, greeting on hover, configurable second site, no demo badge');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
