const {chromium} = require('playwright-core');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const sizes = [[1440, 1000], [1366, 768], [1280, 600], [390, 844], [390, 667], [360, 640], [320, 568]];
    for (const [width, height] of sizes) {
      const page = await browser.newPage({viewport: {width, height}, reducedMotion: 'reduce'});
      await page.route('https://skynet.ru/**', route => route.fulfill({body: '<html></html>'}));
      const state = {state: {stage: 'welcome'}, messages: [], revision: 0, addresses: []};
      await page.route('**/api/session/', route => route.fulfill({json: state}));
      await page.route('**/api/event/', route => route.fulfill({json: {...state, revision: 1, state: {stage: 'housing'}, messages: [{role: 'user', text: 'Подключить интернет'}]}}));
      await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
      await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
      await page.getByRole('heading', {name: 'Привет, я Ская!'}).waitFor();
      await page.evaluate(() => document.fonts.ready);
      for (const mode of ['welcome', 'topics']) {
        if (mode === 'topics') {
          await page.getByRole('button', {name: /Подключить интернет/}).click();
          await page.getByRole('button', {name: 'Выбрать тему', exact: true}).click();
          await page.getByRole('heading', {name: 'Чем помочь?'}).waitFor();
        }
        const measured = await page.locator('.chat-scroll').evaluate(node => {
          const bounds = node.getBoundingClientRect();
          return {client: node.clientHeight, scroll: node.scrollHeight, mascot: node.querySelector('.welcome-art').getBoundingClientRect().height,
            clipped: [...node.querySelectorAll('.welcome button')].filter(button => {
              const box = button.getBoundingClientRect();
              return box.top < bounds.top - 1 || box.bottom > bounds.bottom + 1 || box.left < bounds.left || box.right > bounds.right;
            }).map(button => button.textContent)};
        });
        if (measured.scroll > measured.client + 1 || measured.clipped.length) throw new Error(`${width}x${height} ${mode}: ${JSON.stringify(measured)}`);
        console.log(`${width}x${height} ${mode}: fits, mascot ${Math.round(measured.mascot)}px`);
        if ((width === 1366 && height === 768) || (width === 390 && height === 667) || width === 320) await page.screenshot({path: path.resolve(__dirname, `../../local-data/ui-check/${mode}-fit-${width}-${height}.png`)});
      }
      await page.close();
    }
    console.log('PASS: welcome and topics fit without scroll or clipped controls at all viewport sizes');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
