const {chromium} = require('playwright-core');

(async () => {
  const executablePath = process.env.CHROME_PATH;
  if (!executablePath) throw new Error('Set CHROME_PATH to your local Chrome executable');
  const browser = await chromium.launch({headless: true, executablePath});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:5173/');
    await page.getByRole('status').filter({hasText: 'Сервер и база данных доступны'}).waitFor();
    await page.route('**/api/health/', route => route.fulfill({
      status: 503, contentType: 'application/json', body: '{"status":"unavailable"}',
    }));
    await page.reload();
    await page.getByRole('status').filter({hasText: 'Сервер или база данных недоступны'}).waitFor();
    if (errors.length) throw new Error(errors.join('\n'));
    console.log('PASS: success and unavailable UI, no JavaScript errors');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error.message); process.exitCode = 1;});
