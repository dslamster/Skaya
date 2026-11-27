const {chromium} = require('playwright-core');
const path = require('path');
const {pathToFileURL} = require('url');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_PATH});
  try {
    for (const width of [390, 760]) {
      const page = await browser.newPage({viewport:{width,height:1000}});
      await page.goto(pathToFileURL(path.resolve(__dirname,'../../local-data/ui-check/mail-mcp-023.html')).href);
      await page.getByRole('heading',{name:'Как начать разговор'}).waitFor();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      if (overflow) throw Error('Horizontal mail overflow at '+width);
      const heading = await page.getByRole('heading',{name:'Как начать разговор'}).boundingBox();
      const previous = await page.getByText('Заголовок:',{exact:false}).boundingBox();
      if (heading.y - previous.y - previous.height < 16) throw Error('Crowded mail sections');
      await page.screenshot({path:path.resolve(__dirname,`../../local-data/ui-check/mail-mcp-023-${width}.png`),fullPage:true});
      await page.close();
    }
    console.log('PASS: synthetic access letter at 390/760, clear start phrase, spacing and no horizontal overflow');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message);process.exitCode=1;});
