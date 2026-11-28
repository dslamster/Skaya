/* Integration review against scripts/review-admin-server.py only. No real mail or models. */
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname,'../..');
const out = path.join(root,'local-data/ui-check/admin');fs.mkdirSync(out,{recursive:true});
const python = path.join(root,'.venv/Scripts/python.exe');
const password = 'Review-only-password-7821!';
function db(code) {
  return execFileSync(python,['-c',"import django; django.setup(); from django.conf import settings; assert settings.DEBUG and settings.DATABASES['default']['NAME']=='skaya_admin_review'; "+code],
    {cwd:path.join(root,'backend'),env:{...process.env,DJANGO_SETTINGS_MODULE:'config.settings',DJANGO_DEBUG:'1',DB_USER:'root',DB_PORT:'3317',DB_NAME:'skaya_admin_review',SKAYA_ENV_FILE:path.join(root,'local-data/skydmin-review.env')},encoding:'utf8'}).trim();
}
function mailCode() {
  return execFileSync(python,['-c',"from pathlib import Path; from email import policy; from email.parser import BytesParser; import re; p=max(Path('local-data/mailbox').glob('*.eml'),key=lambda p:p.stat().st_mtime); m=BytesParser(policy=policy.default).parsebytes(p.read_bytes()); assert str(m['Subject'])=='Вход в панель Скаи'; print(re.search(r'\\b[0-9]{6}\\b',m.get_body(preferencelist=('plain',)).get_content()).group())"],{cwd:root,encoding:'utf8'}).trim();
}
(async()=>{
  // Only clear review-only rate windows so this deterministic check can be rerun.
  db("from config.models import RateWindow,SkydminChallenge; from django.utils import timezone; from datetime import timedelta; RateWindow.objects.all().delete(); SkydminChallenge.objects.update(created_at=timezone.now()-timedelta(minutes=2))");
  const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  try {
    const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
    context.setDefaultTimeout(30000);
    const page=await context.newPage(), errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.goto('http://127.0.0.1:4191/skydmin/');
    await page.getByLabel('Email владельца').waitFor().catch(async error=>{fs.writeFileSync(path.join(out,'login-failure.html'),await page.content());await page.screenshot({path:path.join(out,'login-failure.png'),fullPage:true});throw error;});
    await page.screenshot({path:path.join(out,'login-wide.png'),fullPage:true});
    await page.getByLabel('Email владельца').fill('dslam@mail.ru');
    const isSetup=await page.getByLabel('Пароль',{exact:true}).count()===0;
    if(!isSetup) await page.getByLabel('Пароль',{exact:true}).fill(password);
    await page.getByRole('button',{name:'Получить код на почту'}).click();
    await page.getByLabel('Код входа').waitFor();
    await page.getByLabel('Код входа').fill(mailCode());
    if(isSetup){await page.getByLabel('Новый пароль').fill(password);await page.getByLabel('Повторите пароль').fill(password);}
    await page.getByRole('button',{name:'Войти в управление'}).click();
    await page.getByRole('heading',{name:'Ключи и модели'}).waitFor();
    await page.locator('.adm-key-card').first().waitFor();
    await page.screenshot({path:path.join(out,'keys-wide.png'),fullPage:true});
    await page.getByRole('button',{name:'Добавить ключ'}).click();
    await page.getByLabel('Название',{exact:true}).fill('Проверка UI');
    await page.getByRole('dialog').locator('input[type="password"]').fill('synthetic-browser-secret-review-only');
    await page.getByLabel('Входящие',{exact:true}).fill('10');
    await page.getByLabel('Исходящие',{exact:true}).fill('20');
    await page.screenshot({path:path.join(out,'key-form-wide.png'),fullPage:true});
    await page.getByRole('button',{name:'Сохранить ключ'}).click();
    await page.getByRole('heading',{name:'Проверка UI',exact:true}).waitFor();
    const card=page.locator('.adm-key-card').filter({has:page.getByRole('heading',{name:'Проверка UI',exact:true})});
    await card.getByRole('button',{name:'Отключить',exact:true}).click();
    await card.getByText('Отключён',{exact:true}).waitFor();
    await card.getByRole('button',{name:'Включить',exact:true}).click();
    await card.getByText('Включён',{exact:true}).waitFor();
    await card.getByRole('button',{name:'Поднять Проверка UI'}).click();
    await page.waitForFunction(()=>document.querySelectorAll('.adm-key-card')[1].innerText.includes('Проверка UI'));
    await card.getByRole('button',{name:'Удалить',exact:true}).click();
    await page.getByRole('dialog').getByRole('button',{name:'Удалить ключ',exact:true}).click();
    await page.getByRole('heading',{name:'Проверка UI',exact:true}).waitFor({state:'detached'});
    await page.getByRole('button',{name:'Инструкции Скаи',exact:true}).click();
    const instructions=page.getByLabel('Дополнение владельца',{exact:true});
    await instructions.waitFor().catch(async error=>{fs.writeFileSync(path.join(out,'instructions-failure.html'),await page.content());await page.screenshot({path:path.join(out,'instructions-failure.png'),fullPage:true});throw error;});
    const draft='Объясняй технические термины простыми словами.\nУточняй, что важно семье: работа, игры или фильмы. Проверка '+Date.now();
    await instructions.fill(draft);
    await page.getByRole('radio',{name:'Эталонный',exact:false}).check();
    assert.ok(await page.getByRole('button',{name:'Опубликовать',exact:true}).isDisabled());
    await page.getByRole('button',{name:'Сохранить черновик',exact:true}).click();
    await page.getByText('Черновик сохранён.',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Опубликовать',exact:true}).click();
    await page.getByRole('dialog').getByRole('button',{name:'Подтвердить публикацию'}).click();
    await page.getByText('Версия опубликована.',{exact:false}).waitFor();
    await page.getByRole('dialog').waitFor({state:'detached'});
    const published=await page.evaluate(async()=>{const response=await fetch('/api/skydmin/instructions/');return response.json();});
    assert.equal(published.active.text,draft);
    for(const width of [1440,390,320]) {
      await page.setViewportSize({width,height:width===1440?1000:844});
      await page.getByText('Посмотреть эталонный промпт',{exact:true}).click();
      await page.screenshot({path:path.join(out,`instructions-${width}.png`),fullPage:true});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Instructions have no page overflow');
      const metrics=await instructions.evaluate(element=>{const r=element.getBoundingClientRect(),after=element.nextElementSibling.getBoundingClientRect();return {gap:after.top-r.bottom,outline:getComputedStyle(element).outlineStyle};}).catch(async error=>{fs.writeFileSync(path.join(out,'instructions-failure.html'),await page.content());await page.screenshot({path:path.join(out,'instructions-failure.png'),fullPage:true});throw error;});
      assert.ok(metrics.gap>=7,'Textarea and hint have at least 8px spacing');
      await instructions.focus();
      assert.equal(await instructions.evaluate(element=>getComputedStyle(element).outlineStyle),'solid');
      await page.getByText('Посмотреть эталонный промпт',{exact:true}).click();
    }
    await page.setViewportSize({width:1440,height:1000});
    await page.getByLabel('Использовать дополнение после публикации',{exact:true}).uncheck();
    await page.getByRole('button',{name:'Сохранить черновик',exact:true}).click();
    await page.getByText('Черновик сохранён.',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Опубликовать',exact:true}).click();
    await page.getByRole('dialog').getByRole('button',{name:'Подтвердить публикацию'}).click();
    await page.getByText('Версия опубликована.',{exact:false}).waitFor();
    await page.locator('.adm-prompt-version').nth(1).locator('summary').click();
    await page.locator('.adm-prompt-version').nth(1).getByRole('button',{name:'Вернуть в черновик'}).click();
    await page.getByText('Версия возвращена в черновик.',{exact:false}).waitFor();
    assert.ok(await page.getByLabel('Использовать дополнение после публикации',{exact:true}).isChecked());
    assert.equal(await instructions.inputValue(),draft);
    await page.getByRole('button',{name:'Опубликовать',exact:true}).click();
    await page.getByRole('dialog').getByRole('button',{name:'Подтвердить публикацию'}).click();
    await page.getByText('Версия опубликована.',{exact:false}).waitFor();
    // One primary at a time; custom survives publication of the reference mode.
    const customText='Отвечай кратко. Сравнивай пользу для семьи. Свой промпт '+Date.now();
    async function publishDraft(){
      await page.getByRole('button',{name:'Сохранить черновик',exact:true}).click();
      await page.getByText('Черновик сохранён.',{exact:false}).waitFor();
      await page.getByRole('button',{name:'Опубликовать',exact:true}).click();
      await page.getByRole('dialog').getByRole('button',{name:'Подтвердить публикацию'}).click();
      await page.getByText('Версия опубликована.',{exact:false}).waitFor();
      await page.getByRole('dialog').waitFor({state:'detached'});
    }
    await page.getByRole('radio',{name:'Свой',exact:false}).check();
    const primary=page.getByLabel('Свой основной промпт',{exact:true});
    assert.ok((await primary.inputValue()).length>0,'First custom prompt starts from reference');
    await primary.fill(customText);
    await publishDraft();
    await page.getByRole('heading',{name:'Сейчас работает: свой промпт',exact:true}).waitFor();
    for(const width of [1440,390,320]){
      await page.setViewportSize({width,height:width===1440?1000:844});
      await primary.focus();
      await page.screenshot({path:path.join(out,`instructions-custom-${width}.png`),fullPage:true});
      await page.screenshot({path:path.join(out,`instructions-custom-viewport-${width}.png`)});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      const gap=await primary.evaluate(el=>el.nextElementSibling.getBoundingClientRect().top-el.getBoundingClientRect().bottom);
      assert.ok(gap>=7,'Primary prompt hint has 8px spacing');
    }
    await page.getByRole('radio',{name:'Эталонный',exact:false}).check();
    assert.equal(await primary.count(),0);
    await publishDraft();
    await page.reload();
    await page.getByRole('button',{name:'Инструкции Скаи',exact:true}).click();
    await page.getByRole('radio',{name:'Свой',exact:false}).check();
    assert.equal(await primary.inputValue(),customText,'Custom text persists after reference publication and reload');
    await publishDraft();
    const selected=await page.evaluate(async()=>{const response=await fetch('/api/skydmin/instructions/');return response.json();});
    assert.equal(selected.active.primary_mode,'custom');
    assert.equal(selected.active.primary_text,customText);
    assert.ok(selected.preview.startsWith(customText));
    assert.ok(!selected.preview.includes(selected.base));
    assert.equal(selected.active.text,draft);
    await page.getByRole('radio',{name:'Эталонный',exact:false}).check();
    await publishDraft();
    await page.setViewportSize({width:1440,height:1000});
    await page.getByRole('button',{name:'Расходы',exact:true}).click();
    await page.getByRole('heading',{name:'Журнал вызовов'}).waitFor();
    await page.screenshot({path:path.join(out,'billing-wide.png'),fullPage:true});
    await page.getByRole('button',{name:'Разговоры',exact:true}).click();
    await page.locator('.adm-conversation-row').first().click();
    await page.getByRole('heading',{name:'AI-саммари',exact:true}).waitFor();
    assert.ok((await page.locator('.adm-analysis').innerText()).includes('Высокий интерес'));
    await page.screenshot({path:path.join(out,'conversation-wide.png'),fullPage:true});
    await page.keyboard.press('Escape');
    await page.getByRole('dialog').waitFor({state:'detached'});
    for(const width of [390,320]) {
      await page.setViewportSize({width,height:844});
      const nav=page.getByRole('navigation',{name:'Разделы управления'});
      const box=await nav.boundingBox();
      assert.ok(box && Math.abs(box.x)<1 && Math.abs(box.width-width)<1 && Math.abs(box.y+box.height-844)<1,'Mobile nav spans bottom edge');
      assert.equal(await nav.getByRole('button').count(),6);
      for(const button of await nav.getByRole('button').all()) {const rect=await button.boundingBox();assert.ok(rect.width>=44 && rect.height>=44,'Touch target at least 44px');}
      await page.screenshot({path:path.join(out,`bottom-nav-${width}.png`)});
      await page.screenshot({path:path.join(out,`conversations-${width}.png`),fullPage:true});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No page overflow');
      await page.locator('.adm-conversation-row').first().click();
      await page.getByRole('heading',{name:'AI-саммари',exact:true}).waitFor();
      await page.screenshot({path:path.join(out,`conversation-${width}.png`),fullPage:true});
      assert.ok(await page.getByRole('button',{name:'Закрыть окно',exact:true}).isVisible());
      await page.keyboard.press('Escape');
      await page.getByRole('button',{name:'Ключи и модели',exact:true}).click();
      await page.getByRole('button',{name:'Добавить ключ'}).click();
      await page.screenshot({path:path.join(out,`key-form-${width}.png`),fullPage:true});
      await page.keyboard.press('Escape');
      await page.getByRole('button',{name:'Разговоры',exact:true}).click();
    }
    await page.setViewportSize({width:1440,height:1000});
    await page.getByLabel('Поиск',{exact:true}).fill('хочу подключить');
    await page.getByRole('button',{name:'Показать',exact:true}).click();
    await page.locator('.adm-conversation-row').first().waitFor();
    await page.getByLabel('Поиск',{exact:true}).fill('несуществующий текст 9138');
    await page.getByRole('button',{name:'Показать',exact:true}).click();
    await page.getByText('Разговоров по этим условиям не найдено.',{exact:false}).waitFor();
    await page.getByRole('button',{name:'MCP',exact:true}).click();
    await page.getByLabel('Срок новых доступов, дней').fill('5');
    await page.getByRole('button',{name:'Сохранить настройки'}).click();
    await page.getByText('Настройки сохранены.',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Журнал',exact:true}).click();
    await page.getByRole('heading',{name:'Журнал управления'}).waitFor();
    await page.screenshot({path:path.join(out,'audit-wide.png'),fullPage:true});
    // Public chat still boots using the production MPA build.
    const chat=await context.newPage();await chat.goto('http://127.0.0.1:4191/');
    await chat.locator('.launcher-button').waitFor({timeout:10000}).catch(async()=>{
      assert.ok((await chat.locator('body').innerText()).includes('Ская'));
    });
    assert.deepEqual(errors,[]);
    console.log('PASS: real email OTP/local sink, password setup/login, encrypted key CRUD/order, primary prompt select/publish/reference/custom retained after reload, addition/history, spacing/focus, billing, cached AI summary, filters, MCP, audit; 1440/390/320; public entry smoke');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
