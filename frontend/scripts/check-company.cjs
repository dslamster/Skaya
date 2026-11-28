const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  const out=path.resolve(__dirname,'../../local-data/ui-check');
  fs.mkdirSync(out,{recursive:true});
  try{
    for(const width of [1440,390]){
      const context=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
      context.setDefaultTimeout(20000);
      const page=await context.newPage(),errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      await page.goto(process.env.SKAYA_TEST_URL||'http://127.0.0.1:4173/');
      await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
      await page.getByRole('button',{name:/Подключить интернет/}).click();
      await page.getByRole('button',{name:'Квартира',exact:true}).click();
      await page.getByLabel('Адрес подключения',{exact:true}).fill('Есенина');
      const before=await page.evaluate(async()=>(await(await fetch('/api/session/')).json()).state);
      await page.getByLabel('Ваш вопрос Скае').fill('А какую компанию представляешь?');
      const response=page.waitForResponse(r=>r.url().includes('/api/event/')&&r.request().method()==='POST');
      await page.getByRole('button',{name:'Отправить сообщение'}).click();
      assert.ok((await response).ok());
      const reply=page.locator('.message-row.assistant').last();
      await reply.getByText('виртуальный помощник компании SkyNet',{exact:false}).waitFor();
      const after=await page.evaluate(async()=>(await(await fetch('/api/session/')).json()).state);
      assert.deepEqual(after,before);
      await page.screenshot({path:path.join(out,`company-${width}.png`)});
      await page.getByRole('button',{name:'Продолжить проверку адреса',exact:true}).click();
      assert.equal(await page.getByLabel('Адрес подключения',{exact:true}).inputValue(),'Есенина');
      assert.deepEqual(errors,[]);
      await context.close();
    }
    console.log('PASS: production UI 1440/390, indirect company question, explicit SkyNet reply, preserved stage/address draft, no JavaScript errors');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
