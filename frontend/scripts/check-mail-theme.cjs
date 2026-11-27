const {chromium} = require('playwright-core');
const {pathToFileURL} = require('url');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_PATH});
  try {
    for (const name of ['mail-mcp-023','mail-code-014','mail-receipt-014','mail-manager-014']) {
      for (const theme of ['light','dark']) for (const width of [390,760]) {
        const page = await browser.newPage({viewport:{width,height:1000},colorScheme:theme});
        await page.goto(pathToFileURL(path.resolve(__dirname,`../../local-data/ui-check/${name}.html`)).href);
        const styles = await page.locator('.skaya-body').evaluate(el=>({background:getComputedStyle(el).backgroundColor,color:getComputedStyle(el).color, overflow:document.documentElement.scrollWidth>innerWidth}));
        if(styles.background!=='rgb(255, 255, 255)' || styles.color!=='rgb(38, 60, 45)' || styles.overflow) throw Error(JSON.stringify({name,theme,width,styles}));
        if(name==='mail-mcp-023') await page.screenshot({path:path.resolve(__dirname,`../../local-data/ui-check/mail-theme-${theme}-${width}.png`),fullPage:true});
        await page.close();
      }
    }
    console.log('PASS: 4 synthetic templates, light/dark, 390/760; white card and readable text');
  } finally {await browser.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1});
