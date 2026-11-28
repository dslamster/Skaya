import React, {useEffect, useState} from 'react';
import {Check, Copy, History, RefreshCw, Save, Sparkles} from 'lucide-react';

const date = value => new Intl.DateTimeFormat('ru-RU', {timeZone:'Europe/Moscow',dateStyle:'short',timeStyle:'short'}).format(new Date(value));
const modeName = mode => mode === 'custom' ? 'Свой основной промпт' : 'Эталонный основной промпт';
const fields = ['text', 'enabled', 'primary_mode', 'primary_text'];

export default function Instructions({api, Modal, onDirty}) {
  const [data,setData]=useState(null), [draft,setDraft]=useState(null);
  const [busy,setBusy]=useState(false), [error,setError]=useState(''), [notice,setNotice]=useState(''), [confirm,setConfirm]=useState(false), [editing,setEditing]=useState(null);
  const dirty=!!data&&(fields.some(key=>draft[key]!==data.draft[key])||JSON.stringify(draft.additions)!==JSON.stringify(data.draft.additions));
  const update = patch => setDraft(value=>({...value,...patch}));
  function apply(value){setData(value);setDraft({...value.draft});}
  useEffect(()=>{let live=true;api('instructions/').then(value=>{if(live)apply(value);}).catch(error=>{if(live)setError(error.message);});return()=>{live=false;};},[api]);
  useEffect(()=>{onDirty(dirty);return()=>onDirty(false);},[dirty,onDirty]);
  useEffect(()=>{const leave=event=>{if(dirty){event.preventDefault();event.returnValue='';}};window.addEventListener('beforeunload',leave);return()=>window.removeEventListener('beforeunload',leave);},[dirty]);
  async function reload(){if(dirty&&!window.confirm('Обновить данные и убрать несохранённые правки?'))return;setBusy(true);setError('');try{apply(await api('instructions/'));setNotice('Данные обновлены');}catch(error){setError(error.message);}finally{setBusy(false);}}
  async function act(action,revision){
    if(action==='restore'&&dirty&&!window.confirm('Заменить несохранённые правки выбранной версией?'))return;
    setBusy(true);setError('');setNotice('');
    try{apply(await api('instructions/',{action,version:data.draft.version,...(action==='save'?{...Object.fromEntries(fields.map(key=>[key,draft[key]])), additions:draft.additions}:{}),...(revision?{revision}:{})}));setConfirm(false);setNotice(action==='save'?'Черновик сохранён. Ответы Скаи пока не изменились.':action==='publish'?'Версия опубликована. Она применяется к следующим обращениям к модели.':'Версия возвращена в черновик. Проверьте её и опубликуйте.');}
    catch(error){setError(error.message);setConfirm(false);}finally{setBusy(false);}
  }
  function selectMode(mode){update({primary_mode:mode,...(mode==='custom'&&!draft.primary_text?{primary_text:data.base}:{})});}
  function copyReference(){if(draft.primary_text&&draft.primary_text!==data.base&&!window.confirm('Заменить свой текст копией эталона? Текущий текст будет заменён.'))return;update({primary_mode:'custom',primary_text:data.base});}
  const initial={text:'',enabled:true,primary_mode:'reference',primary_text:''};
  const changed=!!data&&fields.some(key=>(data.active||initial)[key]!==data.draft[key]);
  return <>
    <div className="adm-section-heading"><div><h1>Инструкции Скаи</h1><p>Основное правило и дополнительные пожелания</p></div><Sparkles size={27}/></div>
    {error&&<div className="adm-notice adm-error" role="alert">{error} <button disabled={busy} onClick={reload}>Обновить данные</button></div>}
    {notice&&<div className="adm-notice" role="status">{notice}</div>}
    {!data?<p>Загружаем инструкции</p>:<>
      <section className="adm-panel adm-instructions-summary"><div><span className="adm-tag adm-good">{data.active?`Версия ${data.active.revision}`:'Исходная настройка'}</span><h2>Сейчас работает: {data.active?.primary_mode==='custom'?'свой промпт':'эталон'}</h2><p className="adm-hint">{data.active?.additions?.some(x=>x.enabled)?'Дополнения владельца включены. ':'Без включённых дополнений. '}Одновременно действует один основной промпт — на сайте и через MCP.</p></div><button disabled={busy} onClick={reload}><RefreshCw size={17}/> Обновить</button></section>
      <section className="adm-panel adm-form"><div><h2>Основной системный промпт</h2><p className="adm-hint">Выберите один вариант. Эталон всегда сохранён; свой текст остаётся в настройках при переключении на эталон.</p></div>
        <fieldset className="adm-prompt-modes" disabled={busy}><legend>Какой основной промпт использовать после публикации</legend>
          <label className="adm-prompt-mode"><input type="radio" name="primary-prompt" value="reference" checked={draft.primary_mode==='reference'} onChange={()=>selectMode('reference')}/><span><strong>Эталонный</strong><small>Сохранён в проекте, доступен для возврата в любой момент</small></span></label>
          <label className="adm-prompt-mode"><input type="radio" name="primary-prompt" value="custom" checked={draft.primary_mode==='custom'} onChange={()=>selectMode('custom')}/><span><strong>Свой</strong><small>Редактируемый текст, используется вместо эталона</small></span></label>
        </fieldset>
        {draft.primary_mode==='reference'?<details><summary>Посмотреть эталонный промпт</summary><pre className="adm-prompt-text">{data.base}</pre></details>:<>
          <div className="adm-instruction-field"><label htmlFor="adm-primary-instructions">Свой основной промпт</label><textarea id="adm-primary-instructions" rows={12} maxLength={data.primary_max_length} value={draft.primary_text} disabled={busy} onChange={event=>update({primary_text:event.target.value})} aria-describedby="adm-primary-help"/><span className="adm-hint" id="adm-primary-help">{draft.primary_text.length} / {data.primary_max_length} символов. Правьте свободно; эталон не изменится.</span></div>
          <div><button disabled={busy} onClick={copyReference}><Copy size={17}/> Скопировать эталон в свой</button></div>
        </>}
      </section>
      <section className="adm-panel adm-form"><div><h2>Дополнительные инструкции</h2><p className="adm-hint">Добавляются к выбранному основному промпту. Например: объяснять термины простыми словами и сравнивать варианты. Не добавляйте ключи, пароли и персональные данные.</p></div>
        {draft.additions.length===0?<p className="adm-hint">Дополнений пока нет</p>:draft.additions.map(item=><div className="adm-addition-row" key={item.id}><button className="adm-addition-open" onClick={()=>setEditing({...item})}><span><strong>{item.name}</strong><small>{item.enabled?'Включено':'Отключено'} · {item.text.slice(0,90)}</small></span></button><button onClick={()=>setEditing({...item})}>Редактировать</button><button onClick={()=>update({additions:draft.additions.map(x=>x.id===item.id?{...x,enabled:!x.enabled}:x)})}>{item.enabled?'Отключить':'Включить'}</button><button onClick={()=>{if(window.confirm(`Удалить дополнение «${item.name}» из черновика?`))update({additions:draft.additions.filter(x=>x.id!==item.id)});}}>Удалить</button></div>)}
        <div><button onClick={()=>setEditing({id:crypto.randomUUID(),name:'',text:'',enabled:true})}>Добавить дополнение</button></div>
        <div className="adm-instructions-actions"><button disabled={busy||!dirty||(draft.primary_mode==='custom'&&!draft.primary_text.trim())} onClick={()=>act('save')}><Save size={17}/> Сохранить черновик</button><button className="adm-primary" disabled={busy||dirty||!changed} onClick={()=>setConfirm(true)}><Check size={17}/> Опубликовать</button></div>
        <p className="adm-hint">Черновик {data.draft.version}{dirty?' · есть несохранённые правки':''}. Сохраните и опубликуйте основной промпт и список дополнений вместе. Изменения действуют на следующие ответы.</p>
      </section>
      <section className="adm-panel adm-form"><h2>Ограничения сервиса</h2><p className="adm-hint">Они применяются к обоим вариантам: роль Скаи в SkyNet, подтверждённые факты, уважительное общение и защита секретов. Формы, согласия, коды, права доступа и стандартные ответы проверяются сервером и не меняются через промпт.</p><details><summary>Посмотреть ограничения</summary><pre className="adm-prompt-text">{data.boundaries}</pre></details></section>
      <section className="adm-panel adm-form"><div className="adm-list-heading"><h2>История публикаций</h2><History size={21}/></div><p className="adm-hint">Последние 20 версий с выбранным режимом и обоими текстами. Возврат помещает всю версию в черновик; затем её нужно опубликовать.</p>{!data.history.length?<p>Публикаций пока нет</p>:data.history.map(item=><details className="adm-prompt-version" key={item.revision}><summary>Версия {item.revision} · {date(item.created_at)} · {item.primary_mode==='custom'?'свой':'эталон'}{data.active?.revision===item.revision?' · действует сейчас':''}</summary><p>{modeName(item.primary_mode)}</p>{item.primary_mode==='custom'&&item.primary_text&&<pre className="adm-prompt-text">{item.primary_text}</pre>}<p>Дополнение {item.enabled?'включено':'отключено'}</p>{item.additions.length?item.additions.map(x=><pre className="adm-prompt-text" key={x.id}>{x.name} · {x.enabled?'включено':'отключено'}{'\n'}{x.text}</pre>):<p>Без дополнений</p>}<button disabled={busy} onClick={()=>act('restore',item.revision)}>Вернуть в черновик</button></details>)}</section>
    </>}
    {editing&&<Modal title={draft.additions.some(x=>x.id===editing.id)?'Редактировать дополнение':'Новое дополнение'} onClose={()=>setEditing(null)}><div className="adm-form"><div className="adm-instruction-field"><label htmlFor="addition-name">Название</label><input id="addition-name" maxLength={100} value={editing.name} onChange={e=>setEditing({...editing,name:e.target.value})}/></div><div className="adm-instruction-field"><label htmlFor="addition-text">Текст инструкции</label><textarea id="addition-text" maxLength={data.max_length} value={editing.text} onChange={e=>setEditing({...editing,text:e.target.value})}/></div><label className="adm-check"><input type="checkbox" checked={editing.enabled} onChange={e=>setEditing({...editing,enabled:e.target.checked})}/> Включено</label><button className="adm-primary" disabled={!editing.name.trim()||!editing.text.trim()} onClick={()=>{update({additions:draft.additions.some(x=>x.id===editing.id)?draft.additions.map(x=>x.id===editing.id?editing:x):[...draft.additions,editing]});setEditing(null);}}>Сохранить в черновик</button></div></Modal>}
    {confirm&&<Modal title="Опубликовать инструкции?" onClose={()=>{if(!busy)setConfirm(false);}}><div className="adm-form"><p>Будет работать: <strong>{modeName(data.draft.primary_mode).toLowerCase()}</strong>. Другой основной промпт не используется. После публикации проверьте несколько диалогов.</p><p>Включённых дополнений: {data.draft.additions.filter(x=>x.enabled).length}. Ограничения сервиса сохраняются.</p><button className="adm-primary" disabled={busy} onClick={()=>act('publish')}>{busy?'Публикуем…':'Подтвердить публикацию'}</button></div></Modal>}
  </>;
}
