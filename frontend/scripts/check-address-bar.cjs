const {chromium} = require('playwright-core');
const path = require('path');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
 try {for(const [width,height] of [[390,844],[320,568],[1440,1000]]){
  const page=await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
  await page.route('https://skynet.ru/**',r=>r.fulfill({body:'<html></html>'}));
  await page.goto('http://127.0.0.1:4173/?open');
  const link=page.getByRole('button',{name:'Продолжить эту беседу по MCP в твоём агенте?'});
  if(await link.count()) throw Error('MCP on welcome');
  await page.getByRole('button',{name:/Подключить интернет/}).click();
  await page.getByRole('button',{name:'Квартира',exact:true}).click();
  await page.getByLabel('Адрес подключения',{exact:true}).fill('Есенина улица 1 к 2');
  await page.getByRole('button',{name:'Проверить адрес',exact:true}).click();
  const tag=page.getByRole('button',{name:'Дом подключён'}); await tag.waitFor();
  if(await page.locator('.address-result').count()) throw Error('Large status card remains');
  await link.waitFor();
  const boxes=await Promise.all([tag.boundingBox(),page.locator('.composer').boundingBox(),link.boundingBox()]);
  if(boxes[0].y+boxes[0].height>boxes[1].y || boxes[1].y+boxes[1].height>boxes[2].y || boxes[2].y+boxes[2].height>height) throw Error('Overlapping controls');
  await tag.click(); await page.locator('.address-popover').getByText('Есенина улица 1 к 2').waitFor();
  await page.locator('#chat-input').click();
  if (await page.locator('.address-popover').count()) throw Error('Outside click did not close address');
  await tag.click(); await page.keyboard.press('Escape');
  if (await page.locator('.address-popover').count() || !await tag.evaluate(el=>el===document.activeElement)) throw Error('Escape did not close or restore focus');
  await tag.click();
  await page.screenshot({path:path.resolve(__dirname,`../../local-data/ui-check/address-tag-${width}.png`)});
  await page.getByRole('button',{name:'Изменить адрес',exact:true}).click();
  await page.getByLabel('Адрес подключения',{exact:true}).waitFor();
  if(await tag.count()) throw Error('Old status remains');
  await page.close();
 } console.log('PASS: status tag, address popup, edit, MCP placement, 320/390/desktop');}
 finally {await browser.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1});
