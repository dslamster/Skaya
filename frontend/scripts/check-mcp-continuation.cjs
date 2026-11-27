const {chromium} = require('playwright-core');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    for (const [width,height] of [[390,844],[1440,1000]]) {
      const page = await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
      const base = {state:{stage:'welcome'},messages:[],revision:0,addresses:[],mcp_available:true,mail_status:{}};
      await page.route('https://skynet.ru/**', route => route.fulfill({body:'<html></html>'}));
      await page.route('**/api/session/', route => route.fulfill({json:base}));
      await page.route('**/api/event/', async route => {
        const req=route.request().postDataJSON();
        const intro=req.action==='mcp-intro';
        await route.fulfill({json:{...base,revision:intro?2:1,state:{stage:'housing'},messages:[{role:'assistant',text:intro?'Продолжим этот диалог позже':'Где хотите подключить интернет?',...(intro?{form:'mcp'}:{})}]}});
      });
      await page.goto('http://127.0.0.1:4173/?open');
      await page.getByRole('heading',{name:'Привет, я Ская!'}).waitFor();
      if(await page.getByRole('button',{name:'Можем продолжить по MCP'}).isVisible()) throw Error('MCP shown on welcome');
      await page.getByRole('button',{name:/Подключить интернет/}).click();
      await page.getByRole('button',{name:'Можем продолжить по MCP'}).click();
      await page.getByLabel('Email для доступа').waitFor();
      const back=page.getByRole('button',{name:'Продолжим здесь'});
      const style=await back.evaluate(el=>getComputedStyle(el).textDecorationLine);
      if(style.includes('underline')) throw Error('Return button underlined');
      await page.screenshot({path:path.resolve(__dirname,`../../local-data/ui-check/mcp-continuation-${width}.png`)});
      await back.click();
      await page.getByRole('button',{name:'Квартира',exact:true}).waitFor();
      await page.close();
    }
    console.log('PASS: MCP in active conversation, return, mobile and desktop');
  } finally {await browser.close();}
})().catch(error=>{console.error(error.message);process.exitCode=1});
