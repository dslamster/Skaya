const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'../..');
const url=pathToFileURL(path.join(root,'presentation/skaya-public.html')).href;
const out=path.join(root,'local-data/ui-check/public-guide');fs.mkdirSync(out,{recursive:true});
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});try{
const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});const page=await context.newPage(),errors=[],requests=[];
page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
await page.goto(url);assert.equal(await page.getByRole('tab').count(),3);assert.equal(await page.locator('[role=tabpanel]:visible').count(),1);
assert.equal(await page.locator('#features .feature').count(),38);assert.equal(await page.locator('#scenarios details').count(),24);assert.equal(await page.locator('#technology details').count(),23);
await page.screenshot({path:path.join(out,'features-1440.png')});await page.locator('#tab-features').focus();await page.keyboard.press('ArrowRight');assert.equal(await page.locator('#tab-scenarios').getAttribute('aria-selected'),'true');assert.equal(await page.locator('#scenarios details[open]').count(),1);await page.screenshot({path:path.join(out,'scenes-1440.png')});await page.locator('#tab-technology').click();assert.equal(await page.locator('[role=tabpanel]:visible').count(),1);
await page.getByRole('searchbox').fill('MCP');assert.ok(await page.locator('#technology details:visible').count()>0);await page.getByRole('searchbox').fill('');
for(const width of [1440,768,390,320]){await page.setViewportSize({width,height:850});for(const id of ['features','scenarios','technology']){await page.locator('#tab-'+id).click();const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);assert.equal(overflow,false,`${id} overflow ${width}`)}if(width===390){await page.locator('#tab-features').click();await page.screenshot({path:path.join(out,'features-390.png'),fullPage:true})}}
const text=await page.locator('main').evaluate(node=>node.textContent);assert.doesNotMatch(text,/хакатон|жюри|защит[аыеуы]|заказчик|проект|skynet\.dwashaga|dslam@mail|лицензи[яи]|шрифт/i);assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
const nojs=await browser.newContext({javaScriptEnabled:false});const plain=await nojs.newPage();await plain.goto(url);assert.equal(await plain.locator('[role=tabpanel]:visible').count(),3);await nojs.close();await context.close();console.log('Public guide: tabs, keyboard, offline, no JS, content and responsive widths passed');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
