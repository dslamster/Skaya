import React, {useEffect, useRef, useState} from 'react';
import {ArrowRight, ArrowUp, House, MapPin, Maximize2, MessageCircle, Minimize2, Minus, Router, RotateCcw, ShieldCheck, Sparkles, Tag, X} from 'lucide-react';
import Mascot from './Mascot.jsx';
import FlowControls from './FlowControls.jsx';
import McpAccessForm from './McpAccessForm.jsx';
import useAssistant from './useAssistant.js';

const topics = [
  {id: 'address', label: 'Проверить адрес', icon: MapPin, answer: 'Проверим, есть ли интернет SkyNet в вашем доме. Где хотите подключиться — в квартире или частном доме?'},
  {id: 'tariff', label: 'Подобрать тариф', icon: Sparkles, answer: 'Давайте найдём скорость под ваши задачи. Сколько человек будут пользоваться интернетом и что обычно делают в сети?'},
  {id: 'router', label: 'Проверить роутер', icon: Router, answer: 'Помогу разобраться с роутером. Напишите его модель — обычно она указана на наклейке снизу. Если сигнал слабый, расскажите, в каких комнатах.'},
  {id: 'promo', label: 'Узнать об акциях', icon: Tag, answer: 'Акции могут отличаться от дома к дому. Для точного подбора начнём с адреса подключения.'},
];

// Hide only the two obsolete engine notices in existing history; retain actual errors and demo labels.
const messageText = text => text.replace(/\n\n(?:Справочная подсказка без генерации ИИ\.|Сейчас ИИ недоступен; это справочная подсказка без генерации\.)\s*$/, '');
// Render only paired bold markers as React text, never raw HTML. Preserve masked profanity.
const formattedMessage = text => messageText(text).split(/(?<!\*)\*\*([^*\n]+)\*\*(?!\*)/g).map((part, index) => index % 2 ? <strong key={index}>{part}</strong> : part);

function Diagnostics() {
  const [status, setStatus] = useState('Проверяем соединение…');
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 8000);
    fetch('/api/health/', {signal: controller.signal})
      .then(response => {if (!response.ok) throw new Error(); return response.json();})
      .then(data => {if (data.status !== 'ok') throw new Error(); if (active) setStatus('Сервер и база данных доступны');})
      .catch(() => {if (active) setStatus('Сервер или база данных недоступны');})
      .finally(() => clearTimeout(timeout));
    return () => {active = false; clearTimeout(timeout); controller.abort();};
  }, []);
  return <main className="diagnostics"><p className="eyebrow">СКАЯ / ДИАГНОСТИКА</p><h1>Проверка соединения</h1><p role="status">{status}</p><a href="/">Вернуться к Скае <ArrowRight size={16}/></a></main>;
}

export default function App() {
  const dialog = useRef(null);
  const launcher = useRef(null);
  const input = useRef(null);
  const history = useRef(null);
  const latestReply = useRef(null);
  const flow = useRef(null);
  const addressBar = useRef(null);
  const [expandedRevision, setExpandedRevision] = useState(null);
  const [open, setOpen] = useState(new URLSearchParams(window.location.search).has('open'));
  const [expanded, setExpanded] = useState(false);
  const [draft, setDraft] = useState('');
  const [showTopics, setShowTopics] = useState(false);
  const [addressOpen, setAddressOpen] = useState(false);
  const [mcpDismissedRevision, setMcpDismissedRevision] = useState(null);
  const topicsTitle = useRef(null);
  const {bundle, busy, error, send, load} = useAssistant(open);
  const messages = bundle?.messages || [];
  const lastMessage = messages.at(-1);
  const showMcp = lastMessage?.form === 'mcp' && mcpDismissedRevision !== bundle?.revision;
  const paused = Boolean(lastMessage?.conversational) && expandedRevision !== bundle?.revision;
  const stage = bundle?.state?.stage || 'welcome';
  const address = bundle?.state?.address;
  const addressLabel = ({connected: 'Дом подключён', waiting: 'Дом в планах подключения', unavailable: 'Подключение не подтверждено', business_only: 'Подключение для физлица не подтверждено', unknown: 'Статус не подтверждён'}[address?.status] || 'Статус не подтверждён') + (address?.stale ? ' · сохранённые данные' : '');
  useEffect(() => setAddressOpen(false), [address?.name, address?.status]);
  useEffect(() => {
    if (!addressOpen) return;
    const outside = event => {if (!addressBar.current?.contains(event.target)) setAddressOpen(false);};
    const escape = event => {if (event.key === 'Escape') {event.preventDefault(); event.stopPropagation(); setAddressOpen(false); addressBar.current?.querySelector('.address-tag')?.focus();}};
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape, true);
    return () => {document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape, true);};
  }, [addressOpen]);
  const resumeLabel = {welcome: 'Выбрать тему', housing: 'Продолжить: тип жилья', address: 'Продолжить проверку адреса', needs: 'Продолжить подбор по задачам', tariff: 'Вернуться к тарифам', router: 'Продолжить проверку роутера', equipment: 'Вернуться к комплекту', contact: 'Продолжить оформление', confirm: 'Вернуться к подтверждению', done: 'Вернуться к итогу'}[stage] || 'Продолжить подбор';
  const [siteConfig, setSiteConfig] = useState({primaryUrl: 'https://skynet.ru/', secondaryUrl: '', primaryLabel: 'Сайт SkyNet', secondaryLabel: 'Новый концепт'});
  const [secondSite, setSecondSite] = useState(false);
  const [hint, setHint] = useState(true);
  const [hovered, setHovered] = useState(false);
  const [gesture, setGesture] = useState({name: 'wave', tick: 0});
  const isDiagnostic = new URLSearchParams(window.location.search).has('diagnostics');
  useEffect(() => {
    const controller = new AbortController();
    fetch('/site-config.json', {signal: controller.signal, cache: 'no-store'})
      .then(response => {if (!response.ok) throw new Error(); return response.json();})
      .then(config => {
        const validUrl = value => {try {return ['http:', 'https:'].includes(new URL(value, window.location.origin).protocol);} catch {return false;}};
        if (typeof config.primaryUrl === 'string' && validUrl(config.primaryUrl)
          && (config.secondaryUrl === '' || (typeof config.secondaryUrl === 'string' && validUrl(config.secondaryUrl)))) setSiteConfig(config);
      }).catch(() => {});
    return () => controller.abort();
  }, []);
  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
    const timer = setInterval(() => {
      if (!open && !document.hidden && !reduce.matches) setGesture(value => ({name: value.name === 'wave' ? 'wink' : 'wave', tick: value.tick + 1}));
    }, 5000);
    return () => clearInterval(timer);
  }, [open]);

  useEffect(() => {
    if (!dialog.current) return;
    if (open && !dialog.current.open) dialog.current.showModal();
    if (!open && dialog.current.open) dialog.current.close();
  }, [open]);
  useEffect(() => {
    if (bundle) requestAnimationFrame(() => {
      const scroll = history.current;
      if (!scroll) return;
      const reply = latestReply.current;
      const top = showTopics ? 0 : reply ? scroll.scrollTop + reply.getBoundingClientRect().top - scroll.getBoundingClientRect().top - 16 : scroll.scrollHeight;
      scroll.scrollTo({top, behavior: 'instant'});
    });
    if (showTopics) topicsTitle.current?.focus();
  }, [bundle?.revision, showTopics]);

  function closeChat() {setOpen(false);}
  function resumeFlow() {
    if (stage === 'welcome') {setShowTopics(true); return;}
    setExpandedRevision(bundle.revision);
    requestAnimationFrame(() => {
      const scroll = history.current;
      if (scroll && flow.current) scroll.scrollTo({top: scroll.scrollTop + flow.current.getBoundingClientRect().top - scroll.getBoundingClientRect().top - 16, behavior: 'instant'});
    });
  }
  function handleDialogKeyDown(event) {
    if (event.key !== 'Tab') return;
    const controls = [...dialog.current.querySelectorAll('button:not(:disabled), textarea, input, a[href], [tabindex="0"]')]
      .filter(node => node.getClientRects().length > 0);
    if (!controls.length) return;
    event.preventDefault();
    const index = controls.indexOf(document.activeElement);
    const next = (index + (event.shiftKey ? -1 : 1) + controls.length) % controls.length;
    controls[next].focus();
  }
  async function selectTopic(id) {
    if (await send({connect: 'start', address: 'address-topic', tariff: 'tariff-topic', router: 'router-topic', promo: 'promo'}[id])) setShowTopics(false);
  }
  async function submit(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    if (await send('text', {value: text})) {setDraft(''); setShowTopics(false);}
  }
  if (isDiagnostic) return <Diagnostics/>;

  return <>
    <main className="site-background" aria-label="Сайт SkyNet на фоне демонстрации">
      <img className="site-snapshot" src="/skynet-background.jpg" alt="Снимок главной страницы SkyNet"/>
      <iframe title={secondSite ? 'Альтернативный сайт заказчика' : 'Официальный сайт SkyNet'} src={secondSite ? siteConfig.secondaryUrl : siteConfig.primaryUrl} className="site-frame" sandbox="allow-scripts allow-same-origin"/>
    </main>
    <nav className="site-switch" aria-label="Фоновый сайт"><button aria-pressed={!secondSite} onClick={() => setSecondSite(false)}>{siteConfig.primaryLabel || 'Сайт SkyNet'}</button><button aria-pressed={secondSite} disabled={!siteConfig.secondaryUrl} title={!siteConfig.secondaryUrl ? 'Укажите secondaryUrl в site-config.json' : undefined} onClick={() => setSecondSite(true)}>{siteConfig.secondaryLabel || 'Новый концепт'}</button></nav>
    <div className={`launcher-area ${open ? 'launcher-hidden' : ''}`} onMouseEnter={() => {setHovered(true); setGesture(value => ({name: 'wave', tick: value.tick + 1}));}} onMouseLeave={() => setHovered(false)}>
      {(hint || hovered) && <div className="hello-note"><button className="hint-close" aria-label="Скрыть приветствие" onClick={() => {setHint(false); setHovered(false);}}><X size={14}/></button><span className="hello-kicker">ВАШ ИНТЕРНЕТ. БЕЗ СЛОЖНОСТЕЙ.</span><strong>Привет, я Ская!</strong><span>Помогу найти вашу скорость.</span></div>}
      <button ref={launcher} className="launcher" aria-label="Открыть виртуального помощника Скаю" aria-haspopup="dialog" onMouseEnter={() => {setHovered(true); setGesture(value => ({name: 'wave', tick: value.tick + 1}));}} onFocus={() => setHovered(true)} onBlur={() => setHovered(false)} onClick={() => setOpen(true)}><Mascot gestureTick={gesture.tick} gesture={gesture.name}/><span className="launcher-chat"><MessageCircle size={19}/></span></button>
    </div>
    <dialog ref={dialog} className={`chat-window${expanded ? ' chat-expanded' : ''}`} aria-labelledby="chat-title" onKeyDown={handleDialogKeyDown} onCancel={event => {event.preventDefault(); closeChat();}} onClose={() => {if (!dialog.current?.open) launcher.current?.focus();}} onClick={event => {if (event.target === dialog.current) {const rect = dialog.current.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) closeChat();}}}>
      <header className="chat-header">
        <div className="header-symbol"><img src="/skynet-logo.svg" width="205" height="120" alt="SkyNet"/></div>
        <div className="header-title"><h2 id="chat-title">Виртуальный помощник</h2><span>Ская · на вашей волне</span></div>
        <div className="header-actions">
          {messages.length > 0 && <button className="icon-button" aria-label="Выбрать тему" title="Выбрать тему" disabled={busy || showTopics} onClick={() => setShowTopics(true)}><House size={19}/></button>}
          <button className="icon-button expand-chat" aria-label={expanded ? 'Вернуть обычный размер' : 'Расширить чат'} title={expanded ? 'Вернуть обычный размер' : 'Расширить чат'} aria-pressed={expanded} onClick={() => setExpanded(value => !value)}>{expanded ? <Minimize2 size={19}/> : <Maximize2 size={19}/>}</button>
          <button className="icon-button minimize" aria-label="Свернуть чат" onClick={closeChat} autoFocus><Minus size={21}/></button>
        </div>
      </header>
      <div ref={history} className="chat-scroll" tabIndex={0} aria-label="История диалога">
        {(messages.length === 0 || showTopics) && <div className={`welcome ${showTopics ? 'welcome-return' : ''}`}>
          <div className="welcome-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><span className="art-dot dot-one"/><span className="art-dot dot-two"/><Mascot/><span className="art-spark"><Sparkles size={17}/></span></div>
          <p className="eyebrow">{showTopics ? 'ВЫБЕРЕМ НОВУЮ ТЕМУ' : 'ДАВАЙТЕ ЗНАКОМИТЬСЯ'}</p><h1 ref={topicsTitle} tabIndex={-1}>{showTopics ? 'Чем помочь?' : <>Привет, я Ская<span>!</span></>}</h1><p className="welcome-description">{showTopics ? 'История и текущий шаг сохранены.' : 'Помогу разобраться с домашним интернетом SkyNet.'}</p>
          {showTopics && <div className="welcome-actions"><button className="resume-conversation" aria-label="Вернуться к текущему шагу" title="Вернуться к текущему шагу" onClick={() => setShowTopics(false)}><ArrowRight size={16}/>Продолжить</button><button className="new-conversation" aria-label="Начать новый диалог" title="Начать новый диалог" disabled={busy} onClick={async () => {if (await send('reset')) {setDraft(''); setShowTopics(false);}}}><RotateCcw size={15}/>Новый диалог</button></div>}
          <button className="connect-button" disabled={busy} onClick={() => selectTopic('connect')}><span className="connect-icon"><House size={22}/></span><span>Подключить интернет<small>Найдём вариант для вашего дома</small></span><ArrowRight size={21}/></button>
          <p className="topics-label">Выберите тему или напишите свой вопрос</p>
          <div className="topics-grid">{topics.map(({id, label, icon: Icon}) => <button className="topic-button" disabled={busy} key={id} onClick={() => selectTopic(id)}><Icon size={19}/><span>{label}</span><ArrowRight className="topic-arrow" size={15}/></button>)}</div>
        </div>}
        {messages.length > 0 && <div className="conversation" hidden={showTopics}><div className="conversation-marker"><span/> Начало разговора</div>
          <div className="messages" role="log" aria-label="Сообщения">{messages.map((message, index) => <div key={index} ref={index === messages.length - 1 && message.role === 'assistant' ? latestReply : undefined} className={`message-row ${message.role}`}>{message.role === 'assistant' && <span className="message-avatar"><Mascot/></span>}<div className="message-bubble">{message.role === 'assistant' && <span className="message-author">Ская</span>}<p>{message.role === 'assistant' ? formattedMessage(message.text) : message.text}</p></div></div>)}</div>
          {showMcp && <McpAccessForm bundle={bundle} busy={busy} send={send} close={() => setMcpDismissedRevision(bundle.revision)}/>}
          {paused && !showMcp && <div className="conversation-resume"><button disabled={busy} aria-expanded={false} aria-controls="current-flow" onClick={resumeFlow}>{resumeLabel}<ArrowRight size={17}/></button>{stage !== 'welcome' && <p>Выбор сохранён. Можно продолжить или задать ещё вопрос.</p>}</div>}
          <div ref={flow} id="current-flow" hidden={paused || showMcp}><FlowControls bundle={bundle} busy={busy} send={send}/></div>
        </div>}
      </div>
      <footer className="chat-footer">{error && <div className="chat-error" role="alert">{error}<button onClick={load} disabled={busy}>Обновить состояние</button></div>}{busy && <p className="operation-status" role="status">Обрабатываю запрос…</p>}{address && !showTopics && <div ref={addressBar} className="address-bar"><button type="button" className={`address-tag address-tag-${address.status}`} aria-expanded={addressOpen} title={address.name} onClick={() => setAddressOpen(v => !v)}>{addressLabel}</button>{addressOpen && <div className="address-popover" role="status"><span>{address.name}</span>{address.stale && <small>По сохранённым данным на {address.checked_at?.slice(0,10)}; обновление недоступно.</small>}<button type="button" disabled={busy} onClick={async () => {if (await send('edit-address')) setAddressOpen(false);}}>Изменить адрес</button></div>}</div>}<form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="chat-input">Ваш вопрос Скае</label><textarea ref={input} id="chat-input" rows={1} maxLength={2000} value={draft} onChange={event => setDraft(event.target.value)} placeholder="Напишите свой вопрос…" onKeyDown={event => {if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {event.preventDefault(); submit(event);}}}/><button className="send-button" type="submit" aria-label="Отправить сообщение" disabled={busy || !draft.trim()}><ArrowUp size={21}/></button></form>{messages.length > 0 && !showTopics && !showMcp ? <button className="mcp-invite" disabled={busy} onClick={() => send('mcp-intro')}>Продолжить эту беседу по MCP в твоём агенте?</button> : <p className="chat-disclaimer"><ShieldCheck size={13}/><span>{bundle?.catalogue?.stale ? `Каталог от ${bundle.catalogue.snapshot_date || "неизвестной даты"} · обновление недоступно` : "Демо-SMS · тестовые заявки"}</span></p>}</footer>
    </dialog>
  </>;
}
