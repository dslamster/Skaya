import React, {useCallback, useEffect, useId, useRef, useState} from 'react';
import {ArrowDown, ArrowUp, ArrowUpRight, Check, ChevronLeft, ChevronRight, CircleAlert, Clock3, KeyRound, LoaderCircle, LogOut, Mail, MessageCircle, Plus, RefreshCw, ShieldCheck, SlidersHorizontal, Sparkles, Trash2, Wallet, X, Cable, ClipboardList} from 'lucide-react';
import Mascot from '../Mascot.jsx';
import Instructions from './Instructions.jsx';

const BASE = '/api/skydmin/';
const providers = {cloudru: 'Cloud.ru', liteai: 'LiteAI'};
const stages = {welcome: 'Начало', housing: 'Тип жилья', address: 'Адрес', needs: 'Потребности', tariff: 'Тариф', router: 'Роутер', equipment: 'Оборудование', contact: 'Контакт', confirm: 'Подтверждение', done: 'Заявка'};
const statusNames = {success: 'Ответ получен', error: 'Ошибка', uncertain: 'Исход неизвестен', invalid_response: 'Неполный ответ', pending: 'Выполняется'};
const date = value => value ? new Intl.DateTimeFormat('ru-RU', {timeZone: 'Europe/Moscow', dateStyle: 'short', timeStyle: 'short'}).format(new Date(value)) : 'Не записано';
const count = value => value === null || value === undefined ? '—' : new Intl.NumberFormat('ru-RU').format(Number(value));
const money = (value, currency='RUB') => value === null || value === undefined ? 'Не рассчитано' : (Number(value) > 0 && Number(value) < .000001 ? '< ' : '') + new Intl.NumberFormat('ru-RU', {style: 'currency', currency, maximumFractionDigits: 6}).format(Number(value) > 0 && Number(value) < .000001 ? .000001 : Number(value));
const duration = seconds => seconds === null ? 'Не записано' : seconds < 60 ? `${seconds} с` : `${Math.floor(seconds / 60)} мин ${seconds % 60} с`;
const day = date => new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Moscow', year: 'numeric', month: '2-digit', day: '2-digit'}).format(date);
const initialFilters = () => ({from: day(new Date(Date.now() - 6 * 86400000)), to: day(new Date()), page: 1});
const params = data => new URLSearchParams(Object.entries(data).filter(([, value]) => value !== '' && value !== undefined)).toString();

function Spinner() {return <LoaderCircle className="adm-spin" size={18} aria-hidden="true"/>;}
function Notice({children, error=false}) {return <div className={`adm-notice${error ? ' adm-error' : ''}`} role={error ? 'alert' : 'status'}><CircleAlert size={18}/><span>{children}</span></div>;}
function Empty({children}) {return <div className="adm-empty"><Sparkles size={26}/><p>{children}</p></div>;}
function Pager({data, onPage}) {return data && data.pages > 1 ? <div className="adm-pager"><span>{data.page} из {data.pages} · записей {count(data.total)}</span><button aria-label="Предыдущая страница" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}><ChevronLeft size={18}/></button><button aria-label="Следующая страница" disabled={data.page >= data.pages} onClick={() => onPage(data.page + 1)}><ChevronRight size={18}/></button></div> : null;}

function Modal({title, children, onClose, wide=false}) {
  const ref = useRef(null), titleId = useId();
  useEffect(() => {const previous = document.activeElement; ref.current.showModal(); return () => {if (previous?.isConnected) previous.focus();};}, []);
  return <dialog ref={ref} className={`adm-dialog${wide ? ' adm-dialog-wide' : ''}`} aria-labelledby={titleId} onCancel={event => {event.preventDefault(); onClose();}} onClick={event => {if (event.target === ref.current) {const r = ref.current.getBoundingClientRect(); if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) onClose();}}}><div className="adm-dialog-head"><h2 id={titleId}>{title}</h2><button className="adm-icon" aria-label="Закрыть окно" onClick={onClose}><X size={21}/></button></div><div className="adm-dialog-body">{children}</div></dialog>;
}

function Login({api, session, onLogin}) {
  const [email, setEmail] = useState(''), [password, setPassword] = useState(''), [repeat, setRepeat] = useState(''), [code, setCode] = useState('');
  const [challenge, setChallenge] = useState(null), [recovery, setRecovery] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function submit(event) {
    event.preventDefault(); setError('');
    if (challenge && challenge.purpose !== 'login' && password !== repeat) {setError('Пароли не совпадают.'); return;}
    setBusy(true);
    try {
      if (!challenge) {
        const value = await api('login/start/', {email, password, recovery});
        setChallenge(value); setPassword(''); setRepeat('');
      } else {
        await api('login/verify/', {challenge: challenge.challenge, code, password});
        setCode(''); setPassword(''); await onLogin();
      }
    } catch (failure) {setError(failure.message);} finally {setBusy(false);}
  }
  return <div className="adm-login-wrap"><section className="adm-login"><div className="adm-login-brand"><img src="/skynet-logo.svg" alt="SkyNet"/><span>Ская · Управление</span><ShieldCheck size={19}/></div><div className="adm-login-mascot"><Mascot/></div><p className="adm-eyebrow">ПАНЕЛЬ ВЛАДЕЛЬЦА</p><h1>{challenge ? 'Проверьте почту' : recovery ? 'Восстановим доступ' : 'Ская под вашим управлением'}</h1><p className="adm-muted">{challenge ? 'Введите код из письма. Он действует 5 минут.' : session.setup_required ? 'Подтвердите почту владельца, затем задайте пароль.' : 'Вход с паролем и подтверждением по почте.'}</p>
    {session.mail_sandbox && <Notice>Локальный стенд: код остаётся в тестовом почтовом ящике этого компьютера.</Notice>}
    {error && <Notice error>{error}</Notice>}
    <form onSubmit={submit} className="adm-form">
      {!challenge ? <><label>Email владельца<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} placeholder="Ваш email"/></label>{!session.setup_required && !recovery && <label>Пароль<input type="password" autoComplete="current-password" required value={password} maxLength={256} onChange={event => setPassword(event.target.value)}/></label>}</> : <><label>Код входа<input autoFocus inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={event => setCode(event.target.value.replace(/\D/g, ''))} placeholder="6 цифр"/></label>{challenge.purpose !== 'login' && <><label>Новый пароль<input type="password" autoComplete="new-password" minLength={12} maxLength={256} required value={password} onChange={event => setPassword(event.target.value)}/><span className="adm-hint">От 12 символов. Используйте уникальный пароль.</span></label><label>Повторите пароль<input type="password" autoComplete="new-password" required value={repeat} onChange={event => setRepeat(event.target.value)}/></label></>}</>}
      <button className="adm-primary" disabled={busy}>{busy ? <Spinner/> : challenge ? <ShieldCheck size={18}/> : <Mail size={18}/>} {challenge ? 'Войти в управление' : 'Получить код на почту'}</button>
    </form>
    <div className="adm-login-actions">{challenge ? <button disabled={busy} onClick={() => {setChallenge(null); setCode(''); setPassword(''); setError('');}}>Начать вход заново</button> : !session.setup_required && <button onClick={() => {setRecovery(!recovery); setPassword(''); setError('');}}>{recovery ? 'Вернуться ко входу' : 'Забыли пароль?'}</button>}<a href="/">Вернуться к Скае <ArrowUpRight size={15}/></a></div>
  </section></div>;
}

function KeyForm({item, api, onSaved, onClose, encryptionReady}) {
  const [form, setForm] = useState(item ? {...item, secret: '', input_price: item.input_price ?? '', output_price: item.output_price ?? ''} : {label: '', provider: 'cloudru', model: 'GigaChat/GigaChat-4-708B-A41', secret: '', enabled: true, input_price: '', output_price: '', currency: 'RUB'});
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const set = (field, value) => setForm(old => ({...old, [field]: value}));
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    const body = Object.fromEntries(['label','provider','model','enabled','input_price','output_price','currency'].map(key => [key, form[key]]));
    body.input_price = String(body.input_price).replace(',', '.'); body.output_price = String(body.output_price).replace(',', '.');
    if (form.secret) body.secret = form.secret;
    try {await api(item ? `keys/${item.id}/` : 'keys/', body); set('secret', ''); await onSaved(); onClose();}
    catch (failure) {setError(failure.message);} finally {setBusy(false);}
  }
  return <Modal title={item ? 'Настроить ключ' : 'Новый ключ модели'} onClose={() => {if (!busy) onClose();}}>{error && <Notice error>{error}</Notice>}{!encryptionReady && <Notice>Для новых секретов задайте SKAYA_KEYS_ENCRYPTION_KEY в приватном env. Настройки существующих ключей из env доступны.</Notice>}<form className="adm-form" onSubmit={submit}>
    <label>Название<input required maxLength={100} value={form.label} onChange={event => set('label', event.target.value)} placeholder="Например, Основной GigaChat"/></label>
    <div className="adm-two"><label>Провайдер<select disabled={Boolean(item)} value={form.provider} onChange={event => setForm(old => ({...old, provider: event.target.value, model: event.target.value === 'cloudru' ? 'GigaChat/GigaChat-4-708B-A41' : 'claude-sonnet-4-6'}))}><option value="cloudru">Cloud.ru</option><option value="liteai">LiteAI</option></select></label><label>Валюта<select value={form.currency} onChange={event => set('currency', event.target.value)}><option value="RUB">RUB</option><option value="USD">USD</option></select></label></div>
    <label>Модель<input required maxLength={160} value={form.model} onChange={event => set('model', event.target.value)}/></label>
    <label>{item ? 'Новый API-ключ' : 'API-ключ'}<input type="password" autoComplete="off" spellCheck="false" required={!item} disabled={!encryptionReady} value={form.secret} maxLength={8192} onChange={event => set('secret', event.target.value)} placeholder={item ? 'Оставьте пустым, чтобы сохранить текущий' : 'Секрет провайдера'}/><span className="adm-hint">Сохранённый секрет не показывается и не возвращается в браузер.</span></label>
    <fieldset><legend>Цена за 1 миллион токенов</legend><div className="adm-two"><label>Входящие<input inputMode="decimal" value={form.input_price} onChange={event => set('input_price', event.target.value)} placeholder="Не задана"/></label><label>Исходящие<input inputMode="decimal" value={form.output_price} onChange={event => set('output_price', event.target.value)} placeholder="Не задана"/></label></div><p className="adm-hint">Укажите цены из кабинета провайдера. Пустая цена означает неизвестный расход; история вызовов сохраняет прежние цены.</p></fieldset>
    <label className="adm-check"><input type="checkbox" checked={form.enabled} onChange={event => set('enabled', event.target.checked)}/> Включён в цепочку ответов</label>
    <button className="adm-primary" disabled={busy || !item && !encryptionReady}>{busy ? <Spinner/> : <Check size={18}/>} Сохранить ключ</button>
  </form></Modal>;
}

function Keys({api}) {
  const [data, setData] = useState(null), [editing, setEditing] = useState(undefined), [removing, setRemoving] = useState(null), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const load = useCallback(async () => {setData(await api('keys/'));}, [api]);
  useEffect(() => {load().catch(error => setError(error.message));}, [load]);
  async function run(fn) {setBusy(true);setError('');try {await fn();await load();} catch (error) {setError(error.message);} finally {setBusy(false);}}
  const active = data?.items.filter(item => item.enabled && item.configured).length || 0;
  async function move(index, direction) {const ids = data.items.map(item => item.id); [ids[index],ids[index+direction]]=[ids[index+direction],ids[index]];await run(() => api('keys/order/', {ids}));}
  return <><div className="adm-section-heading"><div><h1>Ключи и модели</h1><p>Порядок ответов Скаи и резерв при отказе провайдера</p></div><button className="adm-primary" onClick={() => setEditing(null)}><Plus size={18}/> Добавить ключ</button></div>
    {error && <Notice error>{error}</Notice>}
    <div className="adm-banner"><ShieldCheck size={22}/><div><strong>{active ? `${active} ${active === 1 ? 'активный ключ' : 'активных ключа'}` : 'Добавьте первый ключ'}</strong><p>Ская идёт сверху вниз. Последний настроенный активный ключ защищён от отключения и удаления. До четырёх ключей в цепочке.</p></div></div>
    {!data ? <div className="adm-loading"><Spinner/> Загружаем ключи</div> : !data.items.length ? <Empty>Ключей пока нет. Добавьте основной ключ, затем резервный.</Empty> : <div className="adm-key-list">{data.items.map((item, index) => {
      const last = item.enabled && item.configured && active <= 1;
      return <article className={`adm-key-card${!item.enabled ? ' adm-key-off' : ''}`} key={item.id}><div className="adm-key-number">{String(index + 1).padStart(2, '0')}</div><div className="adm-key-info"><div className="adm-key-title"><h2>{item.label}</h2><span className={`adm-tag ${item.enabled && item.configured ? 'adm-good' : ''}`}>{item.enabled ? item.configured ? 'Включён' : 'Не настроен' : 'Отключён'}</span></div><p>{providers[item.provider]} <span className="adm-mono">{item.model}</span></p><p className="adm-hint">{item.source === 'env' ? 'Секрет в приватном env' : 'Секрет зашифрован'} · Вход {money(item.input_price, item.currency)} / выход {money(item.output_price, item.currency)} за 1 млн токенов</p><div className="adm-key-actions"><button onClick={() => setEditing(item)} disabled={busy}><SlidersHorizontal size={16}/> Настроить</button><button onClick={() => run(() => api(`keys/${item.id}/`, {enabled: !item.enabled}))} disabled={busy || last} title={last ? 'Последний активный ключ' : undefined}>{item.enabled ? 'Отключить' : 'Включить'}</button><button className="adm-danger" onClick={() => setRemoving(item)} disabled={busy || last} title={last ? 'Последний активный ключ' : undefined}><Trash2 size={16}/> Удалить</button></div></div><div className="adm-order"><button className="adm-icon" aria-label={`Поднять ${item.label}`} disabled={busy || index === 0} onClick={() => move(index, -1)}><ArrowUp size={19}/></button><button className="adm-icon" aria-label={`Опустить ${item.label}`} disabled={busy || index === data.items.length - 1} onClick={() => move(index, 1)}><ArrowDown size={19}/></button></div></article>;
    })}</div>}
    <p className="adm-footnote">Активность ключа означает включение в цепочку. Доступность модели и лимиты определяет провайдер. Неудачная попытка тоже может иметь стоимость.</p>
    {editing !== undefined && <KeyForm item={editing} api={api} onSaved={load} onClose={() => setEditing(undefined)} encryptionReady={data?.encryption_ready}/>}
    {removing && <Modal title="Удалить ключ?" onClose={() => setRemoving(null)}><p>Секрет «{removing.label}» будет удалён из реестра. История расходов сохранится.</p><div className="adm-dialog-actions"><button onClick={() => setRemoving(null)}>Отмена</button><button className="adm-danger" disabled={busy} onClick={() => run(async () => {await api(`keys/${removing.id}/`, undefined, 'DELETE');setRemoving(null);})}><Trash2 size={17}/> Удалить ключ</button></div></Modal>}
  </>;
}

function DateFields({value, set}) {return <><label>С даты<input type="date" value={value.from} onChange={event => set({...value, from: event.target.value})}/></label><label>По дату<input type="date" value={value.to} onChange={event => set({...value, to: event.target.value})}/></label></>;}

function Billing({api}) {
  const [filters,setFilters] = useState(initialFilters), [applied,setApplied] = useState(initialFilters), [data,setData] = useState(null), [error,setError] = useState('');
  useEffect(() => {let live=true;setError('');api('billing/?'+params(applied)).then(value => {if(live)setData(value);}).catch(error => {if(live)setError(error.message);});return()=>{live=false;};}, [api,applied]);
  return <><div className="adm-section-heading"><div><h1>Расходы на модели</h1><p>Вызовы Скаи, токены и стоимость по вашим тарифам</p></div><Wallet size={27}/></div>
    <form className="adm-filters" onSubmit={event => {event.preventDefault();setApplied({...filters,page:1});}}><DateFields value={filters} set={setFilters}/><label>Назначение<select value={filters.purpose || ''} onChange={event=>setFilters({...filters,purpose:event.target.value})}><option value="">Все вызовы</option><option value="dialogue">Ответы посетителям</option><option value="analysis">Анализ разговоров</option></select></label><button className="adm-primary"><RefreshCw size={17}/> Показать</button></form>
    {error && <Notice error>{error}</Notice>}
    {data && <><div className="adm-metrics">{data.totals.map(total=><div className="adm-metric" key={total.currency}><span>Расчёт расходов · {total.currency}</span><strong>{money(total.cost,total.currency)}</strong><small>{count(total.calls)} вызовов · {count(total.unknown_cost)} без расчёта</small></div>)}<div className="adm-metric"><span>Начало учёта</span><strong className="adm-date-metric">{data.first_record ? date(data.first_record) : 'Пока нет вызовов'}</strong><small>Прежние расходы не восстанавливаем</small></div></div><Notice>Это расчёт по токенам и ценам ключа, а не счёт или баланс провайдера. Неизвестный расход не считается нулевым. Валюты не складываются.</Notice>
      {!data.groups.length ? <Empty>За выбранный период вызовов моделей нет. Кнопочные шаги и справочные ответы могут работать без обращения к модели.</Empty> : <><section className="adm-panel"><h2>По ключам</h2><div className="adm-table-wrap"><table><thead><tr><th>Ключ и модель</th><th>Вызовы</th><th>Входящие токены</th><th>Исходящие</th><th>Расход</th><th>Без расчёта</th></tr></thead><tbody>{data.groups.map((row,index)=><tr key={index}><td><strong>{row.key_label}</strong><small>{row.model}</small></td><td>{count(row.calls)}<small>неуспешных: {count(row.errors)}</small></td><td>{count(row.input_tokens)}</td><td>{count(row.output_tokens)}</td><td>{money(row.cost,row.currency)}</td><td>{count(row.unknown_cost)}</td></tr>)}</tbody></table></div></section><section className="adm-panel"><h2>Журнал вызовов</h2><div className="adm-table-wrap"><table><thead><tr><th>Время</th><th>Ключ</th><th>Назначение</th><th>Результат</th><th>Токены вход / выход</th><th>Стоимость</th></tr></thead><tbody>{data.items.map(row=><tr key={row.id}><td>{date(row.created_at)}<small>{row.latency_ms === null ? '—' : row.latency_ms+' мс'}</small></td><td>{row.key_label}</td><td>{row.purpose === 'analysis' ? 'Анализ' : 'Диалог'}{row.instructions_revision!==null&&row.instructions_revision!==undefined&&<small>Инструкции: {row.instructions_revision||'базовые'}</small>}</td><td>{statusNames[row.status] || row.status}<small>{row.error_code}</small></td><td>{count(row.input_tokens)} / {count(row.output_tokens)}</td><td>{money(row.cost,row.currency)}</td></tr>)}</tbody></table></div><Pager data={data} onPage={page=>setApplied({...applied,page})}/></section></>}
    </>}
  </>;
}

function ConversationModal({id,api,onClose}) {
  const [data,setData] = useState(null), [summary,setSummary] = useState(null), [busy,setBusy] = useState(false), [error,setError] = useState('');
  const live = useRef(true);
  async function generate(row,refresh=false) {setBusy(true);try{const value=await api(`conversations/${id}/summary/`,{revision:row.revision,refresh});if(live.current)setSummary(value);}catch(error){if(live.current)setError(error.message);}finally{if(live.current)setBusy(false);}}
  useEffect(()=>{live.current=true;api(`conversations/${id}/`).then(row=>{if(!live.current)return;setData(row);setSummary(row.analysis);if(!row.analysis)generate(row);}).catch(error=>{if(live.current)setError(error.message);});return()=>{live.current=false;};},[id,api]);
  const value = summary?.data?.summary ? summary.data : data?.baseline;
  const levels = {high:'Высокий интерес',medium:'Есть интерес',low:'Низкий интерес',unknown:'Недостаточно данных'};
  return <Modal wide title={`Разговор ${id.slice(0,8).toUpperCase()}`} onClose={onClose}>{error&&<Notice error>{error}</Notice>}{!data ? <div className="adm-loading"><Spinner/> Открываем разговор</div> : <><div className="adm-conversation-facts"><span><Clock3 size={16}/> Период: {duration(data.duration_seconds)}</span><span>{count(data.message_count)} сообщений</span><span className={`adm-tag ${data.submitted?'adm-good':''}`}>{data.result}</span></div><div className="adm-conversation-grid"><aside className="adm-analysis"><div className="adm-analysis-title"><Sparkles size={20}/><h3>{summary?.status==='ready'?'AI-саммари':'Сводка по диалогу'}</h3></div>{busy&&<p className="adm-loading"><Spinner/> Ская анализирует разговор</p>}{summary?.status==='unavailable'&&<p className="adm-hint">AI-анализ недоступен. Ниже факты и сводка без генерации.</p>}<p>{value?.summary}</p><dl><dt>Перспективы</dt><dd>{levels[value?.prospect_level] || 'Недостаточно данных'}</dd>{value?.evidence&&<><dt>Основание оценки</dt><dd>«{value.evidence}»</dd></>}<dt>Причины незавершения</dt><dd>{value?.failure_reason}</dd><dt>Следующий шаг</dt><dd>{value?.next_action}</dd><dt>Выбранный адрес</dt><dd>{data.address || 'Ещё не выбран'}</dd><dt>Текущий этап</dt><dd>{stages[data.stage] || data.stage}</dd></dl><p className="adm-hint">Перспективы — оценка по переписке. Итог заявки определяется сохранённой записью.</p><button disabled={busy} onClick={()=>generate(data,summary?.status!=='pending')}><RefreshCw size={16}/> {summary?.status==='pending'?'Проверить результат':'Обновить анализ'}</button>{summary?.status==='pending'&&!busy&&<p className="adm-hint">Анализ уже запущен. Закройте окно и откройте позже, чтобы прочитать результат.</p>}</aside><div className="adm-transcript" aria-label="Переписка"><p className="adm-hint">Начало {date(data.created_at)} · время по Москве</p>{data.messages.map((message,index)=><article className={`adm-message ${message.role==='user'?'adm-user-message':''}`} key={index}><header><strong>{message.role==='user'?'Посетитель':'Ская'}</strong>{message.at&&<time>{date(message.at)}</time>}</header><p>{message.text}</p></article>)}</div></div></>}</Modal>;
}

function Conversations({api}) {
  const [filters,setFilters] = useState({...initialFilters(),q:'',stage:'',result:''}), [applied,setApplied] = useState({...initialFilters(),q:'',stage:'',result:''}), [data,setData] = useState(null), [error,setError] = useState(''), [selected,setSelected] = useState(null);
  useEffect(()=>{let live=true;setError('');api('conversations/?'+params(applied)).then(value=>{if(live)setData(value);}).catch(error=>{if(live)setError(error.message);});return()=>{live=false;};},[api,applied]);
  return <><div className="adm-section-heading"><div><h1>Разговоры со Скаей</h1><p>История, результат подбора и возможности продолжения</p></div><MessageCircle size={27}/></div><form className="adm-filters" onSubmit={event=>{event.preventDefault();setApplied({...filters,page:1});}}><DateFields value={filters} set={setFilters}/><label>Этап<select value={filters.stage} onChange={event=>setFilters({...filters,stage:event.target.value})}><option value="">Все этапы</option>{Object.entries(stages).map(([key,value])=><option key={key} value={key}>{value}</option>)}</select></label><label>Результат<select value={filters.result} onChange={event=>setFilters({...filters,result:event.target.value})}><option value="">Все разговоры</option><option value="submitted">С тестовой заявкой</option><option value="progress">Подбор продолжается</option><option value="unfinished">Пауза больше суток</option></select></label><label className="adm-filter-search">Поиск<input maxLength={120} value={filters.q} onChange={event=>setFilters({...filters,q:event.target.value})} placeholder="Адрес или фраза в диалоге"/></label><button className="adm-primary"><RefreshCw size={17}/> Показать</button></form>{error&&<Notice error>{error}</Notice>}
    {!data ? <div className="adm-loading"><Spinner/> Загружаем разговоры</div> : !data.items.length ? <Empty>Разговоров по этим условиям не найдено. Попробуйте другой период или фильтр.</Empty> : <section className="adm-panel"><div className="adm-list-heading"><h2>История</h2><span>{count(data.total)} разговоров</span></div><div className="adm-conversation-list">{data.items.map(row=><button className="adm-conversation-row" key={row.id} onClick={()=>setSelected(row.id)}><div><strong>{date(row.created_at)}</strong><small className="adm-mono">{row.id.slice(0,8).toUpperCase()}</small></div><div><strong>{row.address || 'Адрес ещё не выбран'}</strong><small>{stages[row.stage] || row.stage} · {count(row.message_count)} сообщений</small></div><span className={`adm-tag ${row.submitted?'adm-good':''}`}>{row.submitted?'Тестовая заявка':'Подбор'}</span><ChevronRight size={18}/></button>)}</div><Pager data={data} onPage={page=>setApplied({...applied,page})}/></section>}
    {selected&&<ConversationModal id={selected} api={api} onClose={()=>setSelected(null)}/>}
  </>;
}

function Mcp({api}) {
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[saved,setSaved]=useState(false),[page,setPage]=useState(1);
  const load=useCallback(async()=>setData(await api('mcp/?page='+page)),[api,page]);
  useEffect(()=>{load().catch(error=>setError(error.message));},[load]);
  async function save(event){event.preventDefault();setBusy(true);setError('');setSaved(false);try{await api('mcp/',{enabled:data.enabled,token_days:Number(data.token_days)});await load();setSaved(true);}catch(error){setError(error.message);}finally{setBusy(false);}}
  async function revoke(id){setBusy(true);try{await api(`mcp/${id}/revoke/`,{});await load();}catch(error){setError(error.message);}finally{setBusy(false);}}
  return <><div className="adm-section-heading"><div><h1>Продолжение по MCP</h1><p>Доступ к текущей беседе из внешнего агента</p></div><Cable size={27}/></div>{error&&<Notice error>{error}</Notice>}{saved&&<Notice>Настройки сохранены. Новый срок применяется к новым доступам.</Notice>}{data&&<><form className="adm-panel adm-form adm-mcp-form" onSubmit={save}><label className="adm-check"><input type="checkbox" checked={data.enabled} onChange={event=>setData({...data,enabled:event.target.checked})}/> Разрешить MCP</label><label>Срок новых доступов, дней<input type="number" min={1} max={30} required value={data.token_days} onChange={event=>setData({...data,token_days:event.target.value})}/></label><p className="adm-hint">Отключение MCP закрывает обращения через все ключи. Срок уже выданных доступов не меняется; отдельный доступ можно отозвать ниже.</p><button className="adm-primary" disabled={busy}><Check size={18}/> Сохранить настройки</button></form><section className="adm-panel"><h2>Выданные доступы</h2>{!data.items.length?<Empty>Доступов пока нет</Empty>:<div className="adm-table-wrap"><table><thead><tr><th>Получатель</th><th>Выдан</th><th>Действует до</th><th>Статус</th><th>Действие</th></tr></thead><tbody>{data.items.map(row=><tr key={row.id}><td>{row.recipient}<small>Диалог {row.conversation_id.slice(0,8)}</small></td><td>{date(row.created_at)}</td><td>{date(row.expires_at)}</td><td>{!row.enabled?'Отозван':new Date(row.expires_at)<new Date()?'Истёк':'Активен'}</td><td><button disabled={busy||!row.enabled} onClick={()=>revoke(row.id)}>Отозвать</button></td></tr>)}</tbody></table></div>}<Pager data={data} onPage={setPage}/></section></>}</>;
}

function Audit({api}) {
  const [data,setData]=useState(null),[page,setPage]=useState(1),[error,setError]=useState('');
  useEffect(()=>{let live=true;api('audit/?page='+page).then(value=>{if(live)setData(value);}).catch(error=>{if(live)setError(error.message);});return()=>{live=false;};},[api,page]);
  const labels={'auth.code_sent':'Код входа запрошен','auth.login':'Вход владельца','auth.logout':'Выход','key.created':'Ключ добавлен','key.updated':'Ключ обновлён','key.deleted':'Ключ удалён','key.reordered':'Порядок ключей изменён','mcp.settings':'Настройки MCP изменены','mcp.revoked':'Доступ MCP отозван','instructions.save':'Черновик инструкций сохранён','instructions.publish':'Инструкции опубликованы','instructions.restore':'Версия возвращена в черновик'};
  return <><div className="adm-section-heading"><div><h1>Журнал управления</h1><p>Изменения настроек и входы владельца</p></div><ClipboardList size={27}/></div>{error&&<Notice error>{error}</Notice>}{data&&<section className="adm-panel"><div className="adm-table-wrap"><table><thead><tr><th>Время</th><th>Событие</th><th>Объект</th></tr></thead><tbody>{data.items.map((row,index)=><tr key={index}><td>{date(row.created_at)}</td><td>{labels[row.action]||row.action}</td><td className="adm-mono">{row.target || '—'}</td></tr>)}</tbody></table></div><Pager data={data} onPage={setPage}/></section>}</>;
}

export default function AdminApp() {
  const [session,setSession]=useState(null),[error,setError]=useState(''),[tab,setTab]=useState('keys'),[dirty,setDirty]=useState(false);
  const api=useCallback(async(path,data,method)=>{
    const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),40000);
    try {
      const csrf=decodeURIComponent(document.cookie.split('; ').find(value=>value.startsWith('csrftoken='))?.split('=')[1]||'');
      const response=await fetch(BASE+path,{credentials:'same-origin',signal:controller.signal,method:method||(data===undefined?'GET':'POST'),headers:{'Content-Type':'application/json','X-CSRFToken':csrf},...(data===undefined?{}:{body:JSON.stringify(data)})});
      const result=await response.json().catch(()=>({}));
      if(!response.ok){if(response.status===401)setSession(old=>({...old,authenticated:false}));throw new Error(result.error||'Не удалось выполнить запрос.');}
      return result;
    } catch(failure){throw new Error(failure.name==='AbortError'?'Ответ задерживается. Обновите данные перед повтором: действие могло завершиться.':failure.message);} finally{clearTimeout(timer);}
  },[]);
  const load=useCallback(async()=>{setSession(await api('session/'));},[api]);
  useEffect(()=>{load().catch(error=>setError(error.message));},[load]);
  const tabs=[['keys','Ключи и модели',KeyRound],['instructions','Инструкции Скаи',Sparkles],['billing','Расходы',Wallet],['conversations','Разговоры',MessageCircle],['mcp','MCP',Cable],['audit','Журнал',ClipboardList]];
  const Component={keys:Keys,instructions:Instructions,billing:Billing,conversations:Conversations,mcp:Mcp,audit:Audit}[tab];
  return <div className="sky-admin">{!session ? <div className="adm-start">{error?<><Notice error>{error}</Notice><button onClick={()=>{setError('');load().catch(error=>setError(error.message));}}>Повторить</button></>:<><Spinner/> Открываем панель Скаи</>}</div> : !session.authenticated ? <Login api={api} session={session} onLogin={load}/> : <div className="adm-layout"><aside className="adm-sidebar"><a className="adm-brand" href="/skydmin/"><img src="/skynet-logo.svg" alt="SkyNet"/><span>Ская<strong>Управление</strong></span></a><nav aria-label="Разделы управления">{tabs.map(([key,label,Icon])=><button className={tab===key?'adm-nav-active':''} key={key} aria-current={tab===key?'page':undefined} onClick={()=>{if(tab===key)return;if(dirty&&!window.confirm('Есть несохранённые правки. Покинуть раздел?'))return;setTab(key);}}><Icon size={20}/><span className="adm-nav-label">{label}</span></button>)}</nav><div className="adm-owner"><ShieldCheck size={18}/><span>{session.email}</span><button className="adm-icon" aria-label="Выйти из управления" onClick={async()=>{try{await api('logout/',{});await load();}catch(error){setError(error.message);}}}><LogOut size={18}/></button></div></aside><main className="adm-main"><header className="adm-topbar"><span><span className="adm-status-dot"/> Панель владельца</span><a href="/" target="_blank" rel="noopener noreferrer">Открыть Скаю <ArrowUpRight size={17}/></a></header><div className="adm-workspace">{error&&<Notice error>{error}</Notice>}<Component api={api} Modal={Modal} onDirty={setDirty}/></div></main></div>}</div>;
}
