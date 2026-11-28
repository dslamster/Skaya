const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
  const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  const out=path.resolve(__dirname,'../../local-data/ui-check/respect');fs.mkdirSync(out,{recursive:true});
  try{
    for(const width of [1440,390]){
      const context=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
      const page=await context.newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));
      await page.goto('http://127.0.0.1:4173/');
      await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
      await page.getByRole('button',{name:/Подключить интернет/}).click();
      await page.getByRole('button',{name:'Квартира',exact:true}).click();
      await page.getByLabel('Адрес подключения',{exact:true}).fill('Есенина');
      const before=await page.evaluate(async()=>(await(await fetch('/api/session/')).json()).state);
      await page.getByLabel('Ваш вопрос Скае').fill('Блядь, объясни тариф и MCP');
      await page.getByRole('button',{name:'Отправить сообщение'}).click();
      await page.locator('.message-row.assistant').last().getByText(/уважительном тоне/).waitFor();
      assert.equal(await page.locator('.message-row.user').last().innerText(),'Б***ь, объясни тариф и MCP');
      const text=await page.locator('.messages').innerText();assert.ok(!text.includes('Блядь'));
      assert.deepEqual(await page.evaluate(async()=>(await(await fetch('/api/session/')).json()).state),before);
      await page.screenshot({path:path.join(out,`reply-${width}.png`)});
      await page.getByRole('button',{name:'Продолжить проверку адреса',exact:true}).click();
      assert.equal(await page.getByLabel('Адрес подключения',{exact:true}).inputValue(),'Есенина');
      await page.getByLabel('Ваш вопрос Скае').fill('Какую компанию ты представляешь?');
      await page.getByRole('button',{name:'Отправить сообщение'}).click();
      await page.locator('.message-row.assistant').last().getByText(/компании SkyNet/).waitFor();
      await page.reload();
      if(await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).isVisible())await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
      await page.locator('.message-row.user').filter({hasText:'Б***ь'}).waitFor();
      assert.ok(!(await page.locator('.messages').innerText()).includes('Блядь'));
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      await context.close();
    }
    console.log('PASS: respectful reply and masked user message, preserved step/address draft, respectful follow-up, masked reload; 1440/390 production UI; no JS errors');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
