const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  const directory = path.resolve(__dirname, '../../local-data/ui-check');
  fs.mkdirSync(directory, {recursive: true});
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({viewport: {width, height: width === 390 ? 760 : 1000}, reducedMotion: 'reduce'});
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
      await page.getByRole('button', {name: 'Открыть виртуального помощника Скаю'}).click();
      async function ask(text) {
        await page.getByLabel('Ваш вопрос Скае').fill(text);
        const response = page.waitForResponse(response => response.url().includes('/api/event/') && response.request().method() === 'POST');
        await page.getByRole('button', {name: 'Отправить сообщение'}).click();
        const result = await response;
        if (!result.ok()) throw new Error(await result.text());
        await page.locator('.message-row.assistant').last().waitFor();
        await page.waitForTimeout(100);
        return page.locator('.message-row.assistant').last();
      }
      const greeting = await ask('привет');
      if (!(await greeting.innerText()).includes('Здравствуйте')) throw new Error('Greeting was a stub');
      const thinking = await ask('еще думаю');
      if (!(await thinking.innerText()).includes('не торопитесь')) throw new Error('Thinking was not acknowledged');
      if ((await thinking.innerText()).includes('генераци')) throw new Error('Technical generation notice shown');
      await ask('Кто ты?');
      if (!(await page.locator('.message-row.assistant').last().innerText()).includes('виртуальный помощник Ская')) throw new Error('Identity missing');
      await page.locator('.conversation-resume button').click();
      await page.getByRole('button', {name: /Подключить интернет/}).click();
      await page.getByRole('button', {name: 'Квартира', exact: true}).click();
      await page.getByRole('button', {name: /Есенина улица 1 к 2/}).click();
      await page.getByRole('button', {name: /Семья, несколько устройств/}).click();
      await page.getByRole('button', {name: 'Выбрать 1000 Мбит/с'}).click();
      await page.getByLabel('Модель вашего роутера').fill('TP-Link TL-WR841N');
      await page.getByLabel('В дальних комнатах слабый Wi-Fi').check();
      const before = await page.evaluate(async () => (await (await fetch('/api/session/')).json()).state);
      await ask('маршрутизатор — это роутер и есть?');
      if (await page.getByLabel('Модель вашего роутера').isVisible()) throw new Error('Form distracts from reply');
      const after = await page.evaluate(async () => (await (await fetch('/api/session/')).json()).state);
      if (JSON.stringify(before) !== JSON.stringify(after)) throw new Error('Question changed the selection');
      const readable = await page.evaluate(() => {
        const viewport = document.querySelector('.chat-scroll').getBoundingClientRect();
        const replies = document.querySelectorAll('.message-row.assistant');
        const reply = replies[replies.length - 1].getBoundingClientRect();
        return reply.top >= viewport.top - 1 && reply.top < viewport.bottom - 50;
      });
      if (!readable) throw new Error('Reply scrolled out of view');
      await page.screenshot({path: path.join(directory, `dialogue-answer-${width}.png`)});
      await page.getByRole('button', {name: 'Продолжить проверку роутера', exact: true}).click();
      if (await page.getByLabel('Модель вашего роутера').inputValue() !== 'TP-Link TL-WR841N' || !await page.getByLabel('В дальних комнатах слабый Wi-Fi').isChecked()) throw new Error('Form draft lost');
      await page.getByRole('button', {name: 'Проверить роутер', exact: true}).click();
      await page.locator('.equipment-card').filter({hasText: 'TP-Link Deco M4'}).getByRole('button').click();
      await page.getByLabel('Телефон для связи').fill('+7 900 000 00 00');
      await ask('Кто ты');
      if (await page.getByLabel('Телефон для связи').isVisible()) throw new Error('Contact form remained open');
      await page.getByRole('button', {name: 'Продолжить оформление', exact: true}).click();
      if (await page.getByLabel('Телефон для связи').inputValue() !== '+7 900 000 00 00') throw new Error('Phone draft lost');
      if (errors.length) throw new Error(errors.join('\n'));
      console.log(`PASS ${width}: greeting, identity, contextual aside, visible answer, explicit resume, preserved router/contact drafts`);
      await context.close();
    }
    const page = await browser.newPage();
    await page.route('https://skynet.ru/**', route => route.fulfill({body:'<html></html>'}));
    await page.route('**/api/session/', route => route.fulfill({json:{revision:1,state:{stage:'welcome'},addresses:[],messages:[
      {role:'assistant',text:'Помогу разобраться с тарифом.\n\nСправочная подсказка без генерации ИИ.'},
      {role:'assistant',text:'Уточним ваш вопрос.\n\nСейчас ИИ недоступен; это справочная подсказка без генерации.'},
      {role:'assistant',text:'Не удалось проверить адрес. Попробуйте позже.'},
    ]}}));
    await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
    await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
    await page.locator('.messages').waitFor();
    const history = await page.locator('.messages').innerText();
    if(history.includes('генераци')||!history.includes('Не удалось проверить адрес'))throw new Error('Legacy notices or genuine error handled incorrectly');
    console.log('PASS: legacy engine notices hidden; actual operation error preserved');
  } finally {await browser.close();}
})().catch(error => {console.error(error); process.exitCode = 1;});
