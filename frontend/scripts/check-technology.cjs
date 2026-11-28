const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const out=path.resolve(__dirname,'../../local-data/ui-check/technology');fs.mkdirSync(out,{recursive:true});
 try{for(const width of [1440,390]){
  const ctx=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'}), page=await ctx.newPage(), errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:4173/');await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
  await page.getByRole('button',{name:/Подключить интернет/}).click();await page.getByRole('button',{name:'Квартира',exact:true}).click();
  for(const text of ['он на ethernet или оптоволокно','мне нужен тариф на оптоволокно']){
   const before=await page.locator('.message-row.assistant').count();
   await page.getByLabel('Ваш вопрос Скае').fill(text);await page.getByRole('button',{name:'Отправить сообщение'}).click();
   await page.waitForFunction(n=>document.querySelectorAll('.message-row.assistant').length>n,before);
   await page.locator('.message-row.assistant').last().getByText(/уточнить у специалиста SkyNet/).waitFor();
   assert.ok(!(await page.locator('.message-row.assistant').last().innerText()).includes('Хочу правильно вас понять'));
  }
  await page.screenshot({path:path.join(out,`technology-${width}.png`)});
  // Use a synthetic model answer to verify safe React rendering of existing history.
  await page.route('**/api/event/',async route=>{const response=await route.fetch();const body=await response.json();body.messages[body.messages.length-1].text='Тариф **400 Мбит/с** и маска х***ь <img src=x onerror=alert(1)>';await route.fulfill({response,json:body});});
  await page.getByLabel('Ваш вопрос Скае').fill('Расскажи подробнее');await page.getByRole('button',{name:'Отправить сообщение'}).click();
  const last=page.locator('.message-row.assistant').last();await last.getByText('400 Мбит/с',{exact:true}).waitFor();
  assert.equal(await last.locator('strong').innerText(),'400 Мбит/с');assert.ok((await last.innerText()).includes('х***ь'));assert.equal(await last.locator('img').count(),0);assert.deepEqual(errors,[]);
  await ctx.close();
 }console.log('PASS: technology conversation and safe bold rendering; 1440/390');}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
