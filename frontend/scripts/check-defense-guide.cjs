/* Functional and visual review of the standalone offline guide; no product data. */
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'../..');
const out=path.join(root,'local-data/ui-check/defense-guide');fs.mkdirSync(out,{recursive:true});
(async()=>{
  const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  try{
    const context=await browser.newContext({viewport:{width:1440,height:1080},reducedMotion:'reduce'});
    const page=await context.newPage(), errors=[],external=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('request',request=>{if(/^https?:/.test(request.url()))external.push(request.url());});
    await page.goto(pathToFileURL(path.join(root,'presentation/skaya-guide.html')).href);
    await page.evaluate(()=>document.fonts.ready);
    assert.equal(await page.getByRole('tab').count(),3);
    assert.equal(await page.locator('[role=tabpanel]:visible').count(),1);
    await page.screenshot({path:path.join(out,'features-1440.png')});
    // Roving tab focus and visible focus ring.
    await page.getByRole('tab',{name:/Возможности/}).focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.getByRole('tab',{name:/Ситуации/}).getAttribute('aria-selected'),'true');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'tab-scenarios');
    const card=page.locator('#S-01');assert.ok(await card.evaluate(node=>node.open));
    await page.locator('#S-01 > summary').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'scenario-1440.png')});
    await page.getByRole('button',{name:'Скопировать фразу для S-01',exact:true}).click();
    await page.getByRole('status').filter({hasText:/Фраза скопирована|Копирование недоступно/}).waitFor();
    await page.getByRole('button',{name:'Роутер и Wi-Fi',exact:true}).click();
    assert.equal(await page.locator('.scenario:visible').count(),4);
    await page.getByRole('searchbox').fill('неизвестная');
    assert.equal(await page.locator('.scenario:visible').count(),1);
    assert.ok(await page.locator('#S-10').isVisible());
    await page.getByRole('searchbox').fill('zzzz-not-found-137');
    assert.ok(await page.getByRole('heading',{name:'Здесь такого пока не нашлось'}).isVisible());
    await page.getByRole('button',{name:'Сбросить поиск и фильтры',exact:true}).click();
    assert.equal(await page.locator('.scenario:visible').count(),24);
    await page.getByRole('button',{name:'Свернуть все',exact:true}).click();
    assert.equal(await page.locator('.scenario[open]').count(),0);
    await page.getByRole('button',{name:'Раскрыть все',exact:true}).click();
    assert.equal(await page.locator('.scenario[open]').count(),24);
    await page.getByRole('button',{name:'Свернуть все',exact:true}).click();
    await page.getByRole('link',{name:/Открыть сценарий S-22/}).click();
    await page.waitForFunction(()=>document.querySelector('#S-22').open);
    await page.locator('#S-22').evaluate(node=>node.open=false);
    await page.getByRole('link',{name:/Открыть сценарий S-22/}).click();
    await page.waitForFunction(()=>document.querySelector('#S-22').open);
    await page.getByRole('tab',{name:/Как устроено/}).click();
    await page.getByRole('searchbox').fill('config_addresscache');
    assert.equal(await page.locator('.tech-item:visible').count(),1);
    await page.getByRole('button',{name:'Раскрыть все',exact:true}).click();
    await page.locator('.tech-item:visible').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'technology-1440.png')});
    await page.getByRole('button',{name:'Сбросить',exact:true}).click();
    // Capture the expanded release-review explanation for visual inspection.
    await page.getByRole('searchbox').fill('AI-разработке');
    const releaseReview=page.locator('.tech-item:visible');
    await releaseReview.evaluate(node=>node.open=true);
    for(const width of [1440,390,320]){
      await page.setViewportSize({width,height:width===1440?1080:844});
      await releaseReview.screenshot({path:path.join(out,`quality-cycle-${width}.png`)});
    }
    await page.setViewportSize({width:1440,height:1080});
    await page.getByRole('button',{name:'Сбросить',exact:true}).click();
    // Printing includes every panel; restore user expansion state afterwards.
    const openBefore=await page.locator('details[open]').count();
    await page.evaluate(()=>window.dispatchEvent(new Event('beforeprint')));
    await page.emulateMedia({media:'print'});
    assert.equal(await page.locator('[role=tabpanel]:visible').count(),3);
    assert.equal(await page.locator('.scenario:not([open]),.tech-item:not([open])').count(),0);
    await page.pdf({path:path.join(out,'print-check.pdf'),format:'A4',printBackground:true});
    await page.emulateMedia({media:'screen'});
    await page.evaluate(()=>window.dispatchEvent(new Event('afterprint')));
    assert.equal(await page.locator('details[open]').count(),openBefore);
    // Real render at narrow widths, open a long scenario and technical explanation.
    for(const width of [768,390,320]){
      await page.setViewportSize({width,height:width===768?1024:844});
      await page.getByRole('tab',{name:/Возможности/}).click();
      await page.evaluate(()=>scrollTo(0,0));
      await page.screenshot({path:path.join(out,`features-${width}.png`)});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`No overflow at ${width}`);
      await page.getByRole('tab',{name:/Ситуации/}).click();
      await page.locator('#S-01').evaluate(node=>node.open=true);
      await page.locator('#S-01 > summary').scrollIntoViewIfNeeded();
      await page.screenshot({path:path.join(out,`scenario-${width}.png`)});
      const spacing=await page.locator('#S-01 .quote-heading').evaluate(node=>{const a=node.getBoundingClientRect(),b=node.nextElementSibling.getBoundingClientRect();return b.top-a.bottom;});
      assert.ok(spacing>=16,'Copy button/heading do not press on phrase');
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Scenario no overflow ${width}`);
      await page.getByRole('tab',{name:/Как устроено/}).click();
      await page.locator('#tech-06').evaluate(node=>node.open=true);
      await page.locator('#tech-06 > summary').scrollIntoViewIfNeeded();
      await page.screenshot({path:path.join(out,`technology-${width}.png`)});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Tech no overflow ${width}`);
    }
    assert.deepEqual(external,[],'No external requests while browsing offline artifact');
    assert.deepEqual(errors,[]);
    // Verify useful content remains available with scripts disabled.
    const nojs=await browser.newContext({javaScriptEnabled:false});const plain=await nojs.newPage();
    await plain.goto(pathToFileURL(path.join(root,'presentation/skaya-guide.html')).href);
    assert.equal(await plain.locator('[role=tabpanel]:visible').count(),3);
    await nojs.close();
    // Actual clipboard contents on the private loopback preview, no public services.
    const http=await browser.newContext({permissions:['clipboard-read','clipboard-write']});
    const preview=await http.newPage();
    await preview.goto('http://127.0.0.1:4188/');
    await preview.getByRole('tab',{name:/Ситуации/}).click();
    const phrase=await preview.locator('#phrase-S-01').innerText();
    await preview.getByRole('button',{name:'Скопировать фразу для S-01',exact:true}).click();
    await preview.waitForFunction(()=>document.querySelector('#toast').textContent.startsWith('Фраза скопирована'));
    assert.equal(await preview.evaluate(()=>navigator.clipboard.readText()),phrase);
    await http.close();
    console.log('PASS: standalone offline HTML; 3 tabs/keyboard, filtering, search, copy feedback, details, deep link, print-all/restore, no-JS reading; 1440/768/390/320; no overflow or external requests/JS errors');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
