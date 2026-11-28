/* Isolated admin review: synthetic data, local mail only. */
const {chromium}=require('playwright-core');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=path.resolve(__dirname,'../..'), python=path.join(root,'.venv/Scripts/python.exe');
const out=path.join(root,'local-data/ui-check/admin');fs.mkdirSync(out,{recursive:true});
function db(code){return execFileSync(python,['-c',"import django; django.setup(); from django.conf import settings; assert settings.DEBUG and settings.DATABASES['default']['NAME']=='skaya_admin_review'; "+code],{cwd:path.join(root,'backend'),env:{...process.env,DJANGO_SETTINGS_MODULE:'config.settings',DJANGO_DEBUG:'1',DB_USER:'root',DB_PORT:'3317',DB_NAME:'skaya_admin_review',SKAYA_ENV_FILE:path.join(root,'local-data/skydmin-review.env')},encoding:'utf8'}).trim();}
function code(){return execFileSync(python,['-c',"from pathlib import Path; from email import policy; from email.parser import BytesParser; import re; p=max(Path('local-data/mailbox').glob('*.eml'),key=lambda p:p.stat().st_mtime); m=BytesParser(policy=policy.default).parsebytes(p.read_bytes()); assert str(m['Subject'])=='Вход в панель Скаи'; print(re.search(r'\\b[0-9]{6}\\b',m.get_body(preferencelist=('plain',)).get_content()).group())"],{cwd:root,encoding:'utf8'}).trim();}
(async()=>{
 db("from config.models import RateWindow,SkydminChallenge; from django.utils import timezone; from datetime import timedelta; RateWindow.objects.all().delete(); SkydminChallenge.objects.update(created_at=timezone.now()-timedelta(minutes=2))");
 db("from config.models import AssistantPromptSettings,AssistantInstructionVersion; from django.db.models import Max; AssistantPromptSettings.objects.update(draft_text='',draft_enabled=True,active_revision=AssistantInstructionVersion.objects.aggregate(m=Max('revision'))['m'] or 0)");
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});page.setDefaultTimeout(30000);
  await page.goto('http://127.0.0.1:4191/skydmin/');await page.getByLabel('Email владельца').fill('dslam@mail.ru');
  await page.getByLabel('Пароль',{exact:true}).fill('Review-only-password-7821!');
  await page.getByRole('button',{name:'Получить код на почту'}).click();await page.getByLabel('Код входа').waitFor();await page.getByLabel('Код входа').fill(code());await page.getByRole('button',{name:'Войти в управление'}).click();
  await page.getByRole('button',{name:'Инструкции Скаи',exact:true}).click();
  const link=page.getByRole('link',{name:'Открыть Скаю'});assert.equal(await link.getAttribute('target'),'_blank');assert.match(await link.getAttribute('rel'),/noopener/);
  for(const [name,text] of [['Первое','Говори кратко'],['Второе','Объясняй просто']]){
   await page.getByRole('button',{name:'Добавить дополнение'}).click();await page.getByLabel('Название',{exact:true}).fill(name);await page.getByLabel('Текст инструкции').fill(text);await page.getByRole('button',{name:'Сохранить в черновик'}).click();
  }
  const row=page.locator('.adm-addition-row').filter({hasText:'Первое'});await row.getByRole('button',{name:'Отключить'}).click();await row.getByRole('button',{name:/Первое/}).click();await page.getByLabel('Текст инструкции').fill('Говори особенно кратко');await page.getByRole('button',{name:'Сохранить в черновик'}).click();
  for(const width of [1440,390,320]){await page.setViewportSize({width,height:844});await row.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,`additions-${width}.png`)});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));}
  await page.getByRole('button',{name:'Сохранить черновик'}).click();await page.getByText('Черновик сохранён.',{exact:false}).waitFor();await page.getByRole('button',{name:'Опубликовать',exact:true}).click();await page.getByRole('dialog').getByRole('button',{name:'Подтвердить публикацию'}).click();await page.getByText('Версия опубликована.',{exact:false}).waitFor();
  const snapshot=await page.evaluate(async()=>await (await fetch('/api/skydmin/instructions/')).json());assert.ok(snapshot.active.additions.some(x=>x.name==='Первое'&&!x.enabled&&x.text==='Говори особенно кратко'));assert.ok(snapshot.active.additions.some(x=>x.name==='Второе'&&x.enabled));assert.ok(!snapshot.preview.includes('Говори особенно кратко'));assert.ok(snapshot.preview.includes('Объясняй просто'));
  await page.reload();await page.getByRole('button',{name:'Инструкции Скаи',exact:true}).click();await page.locator('.adm-addition-row').filter({hasText:'Первое'}).waitFor();page.once('dialog',d=>d.accept());await page.locator('.adm-addition-row').filter({hasText:'Первое'}).getByRole('button',{name:'Удалить'}).click();assert.equal(await page.locator('.adm-addition-row').filter({hasText:'Первое'}).count(),0);
  console.log('PASS: add/edit/toggle/delete, publish, reload, new-tab link; 1440/390/320');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
