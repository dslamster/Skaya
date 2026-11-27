const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  const output = path.resolve(__dirname, '../../local-data/ui-check');
  fs.mkdirSync(output, {recursive: true});
  try {
    for (const [width, height] of [[390,760],[360,640],[320,568],[600,360],[1440,1000]]) {
      const context = await browser.newContext({viewport:{width,height}});
      const page = await context.newPage();
      await page.goto(process.env.SKAYA_TEST_URL || 'http://127.0.0.1:4173/');
      const frame = await (await page.locator('iframe').elementHandle()).contentFrame();
      await frame.waitForLoadState('domcontentloaded');
      await frame.waitForFunction(() => [...document.querySelectorAll('div')].some(e => getComputedStyle(e).position === 'fixed' && /cookie/i.test(e.textContent) && e.textContent.length < 1500));
      await page.waitForTimeout(1800);
      const cookie = await frame.evaluate(() => {
        const element = [...document.querySelectorAll('div')].find(e => getComputedStyle(e).position === 'fixed' && /cookie/i.test(e.textContent) && e.textContent.length < 1500);
        const box = element.getBoundingClientRect();
        const button = element.querySelector('button').getBoundingClientRect();
        return {top:box.top, height:box.height, button:{x:button.x+button.width/2,y:button.y+button.height/2}};
      });
      const boxes = await page.evaluate(() => ['.launcher-area','.site-switch','.hello-note'].map(selector => {
        const element=document.querySelector(selector);
        if (!element || !element.getClientRects().length) return null;
        const r=element.getBoundingClientRect();
        return {selector,left:r.left,right:r.right,top:r.top,bottom:r.bottom};
      }).filter(Boolean));
      if (width <= 600) {
        for (const box of boxes) {
          if (box.left < -1 || box.right > width+1 || box.top < -1 || box.bottom > height) throw new Error(`Outside viewport ${width} ${JSON.stringify(box)}`);
        }
        const nav = boxes.find(box => box.selector === '.site-switch');
        for (const box of boxes.filter(box => box !== nav)) {
          if (Math.min(box.right,nav.right)-Math.max(box.left,nav.left)>0 && Math.min(box.bottom,nav.bottom)-Math.max(box.top,nav.top)>0) throw new Error('Site switch overlaps mascot/greeting');
        }
        const mascot = await page.locator('.launcher').boundingBox();
        const launcher = boxes.find(box => box.selector === '.launcher-area');
        if (Math.abs((height-launcher.bottom)-15-mascot.height/2)>1) throw new Error('Lift must equal half the mascot height');
        if (Math.abs((height-nav.bottom)-16)>1) throw new Error('Site switch not restored to original bottom');
      } else {
        const bottom = await page.locator('.launcher-area').evaluate(element => getComputedStyle(element).bottom);
        if (bottom !== '24px') throw new Error('Desktop position changed');
      }
      await page.screenshot({path:path.join(output,`mobile-cookie-${width}-${height}.png`)});
      console.log(`PASS ${width}x${height}: half-mascot lift, original switch position; desktop unchanged (cookie ${Math.round(cookie.height)}px)`);
      await context.close();
    }
  } finally {await browser.close();}
})().catch(error=>{console.error(error.message);process.exitCode=1;});
