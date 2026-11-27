const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
  const output = path.resolve(__dirname,'../../local-data/ui-check');
  fs.mkdirSync(output,{recursive:true});
  try {
    for (const [width,height] of [[1440,1000],[1024,768],[600,700],[390,844],[320,568]]) {
      const page = await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
      await page.route('https://skynet.ru/**',route=>route.fulfill({body:'<html></html>'}));
      const bundle={revision:7,state:{stage:'router'},addresses:[],messages:[{role:'user',text:'Помоги выбрать интернет для семьи'},{role:'assistant',text:'Сначала разберёмся с роутером. Скорость тарифа и покрытие Wi-Fi — разные вещи. Напишите модель устройства; если в дальних комнатах слабый сигнал, отметьте это отдельно.'}]};
      await page.route('**/api/session/',route=>route.fulfill({json:bundle}));
      let writes=0;
      await page.route('**/api/event/',route=>{writes++;return route.fulfill({json:bundle});});
      await page.goto(process.env.SKAYA_TEST_URL||'http://127.0.0.1:4173/');
      await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
      await page.getByLabel('Модель вашего роутера').fill('TP-Link TL-WR841N');
      await page.getByLabel('В дальних комнатах слабый Wi-Fi').check();
      await page.getByLabel('Ваш вопрос Скае').fill('А что с покрытием?');
      const normal=await page.locator('dialog').boundingBox();
      if(width<=600){
        if(await page.locator('.expand-chat').isVisible())throw new Error('Mobile expansion control is redundant');
        if(Math.abs(normal.height-(height-16))>1||Math.abs(normal.width-(width-16))>1)throw new Error('Mobile chat does not fill available area');
        await page.setViewportSize({width:1440,height:1000});
        await page.getByRole('button',{name:'Расширить чат',exact:true}).click();
        await page.setViewportSize({width,height});
        if(await page.locator('.expand-chat').isVisible())throw new Error('Expanded control visible after switching to mobile');
        const resized=await page.locator('dialog').boundingBox();
        if(Math.abs(resized.width-(width-16))>1||Math.abs(resized.height-(height-16))>1)throw new Error('Expanded desktop mode escaped mobile viewport');
        if(await page.getByLabel('Модель вашего роутера').inputValue()!=='TP-Link TL-WR841N')throw new Error('Draft lost at breakpoint');
        await page.screenshot({path:path.join(output,`mobile-no-expand-${width}.png`)});
        if(writes)throw new Error('Resize wrote conversation');
        console.log(`PASS ${width}x${height}: no expansion button, fills viewport, desktop/mobile transition, draft preserved`);
        await page.close();
        continue;
      }
      await page.getByRole('button',{name:'Расширить чат',exact:true}).click();
      const expanded=await page.locator('dialog').boundingBox();
      const expectedWidth=Math.min(750,width-16);
      if(Math.abs(expanded.width-expectedWidth)>1||Math.abs(expanded.height-(height-16))>1)throw new Error('Wrong expanded dimensions');
      if(width>=766&&Math.abs(expanded.width-normal.width*1.5)>1)throw new Error('Not 1.5 times normal width');
      if(Math.abs(expanded.y-8)>1||expanded.x<0||expanded.x+expanded.width>width)throw new Error('Expanded window outside viewport');
      const buttons=await page.locator('.header-actions button').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {left:r.left,right:r.right,width:r.width,height:r.height};}));
      for(let i=0;i<buttons.length;i++){if(buttons[i].width<44||buttons[i].height<44||buttons[i].right>width||i&&buttons[i].left<buttons[i-1].right)throw new Error('Header buttons overlap');}
      const headerFits=await page.locator('.chat-header').evaluate(element=>element.scrollWidth<=element.clientWidth);
      if(!headerFits)throw new Error('Header overflows');
      const brandFits=await page.locator('.header-symbol img').evaluate(image=>{
        const r=image.getBoundingClientRect();
        const title=document.querySelector('.header-title');
        const heading=title.querySelector('h2');
        const actions=document.querySelector('.header-actions').getBoundingClientRect();
        return image.complete&&image.naturalWidth===205&&image.naturalHeight===120&&r.width>0&&Math.abs(r.width/r.height-205/120)<.02&&heading.scrollWidth<=heading.clientWidth&&title.getBoundingClientRect().right<=actions.left;
      });
      if(!brandFits)throw new Error('Logo distorted/hidden or title overlaps controls');
      await page.screenshot({path:path.join(output,`expanded-${width}.png`)});
      await page.getByRole('button',{name:'Вернуть обычный размер',exact:true}).press('Space');
      const restored=await page.locator('dialog').boundingBox();
      if(Math.abs(restored.width-normal.width)>1||Math.abs(restored.height-normal.height)>1)throw new Error('Normal size not restored');
      if(await page.getByLabel('Модель вашего роутера').inputValue()!=='TP-Link TL-WR841N'||!await page.getByLabel('В дальних комнатах слабый Wi-Fi').isChecked()||await page.getByLabel('Ваш вопрос Скае').inputValue()!=='А что с покрытием?')throw new Error('Draft lost');
      await page.getByRole('button',{name:'Расширить чат',exact:true}).click();
      await page.getByRole('button',{name:'Свернуть чат',exact:true}).click();
      await page.getByRole('button',{name:'Открыть виртуального помощника Скаю'}).click();
      if(!await page.getByRole('button',{name:'Вернуть обычный размер',exact:true}).isVisible())throw new Error('Expanded mode lost on reopen');
      if(writes)throw new Error('Resize wrote conversation');
      console.log(`PASS ${width}x${height}: expand/restore, keyboard, header, drafts, reopen, no writes`);
      await page.close();
    }
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
