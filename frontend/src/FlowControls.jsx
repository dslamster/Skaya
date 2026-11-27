import React, {useEffect, useState} from 'react';
import {ArrowRight, Check, CircleCheck, CircleHelp, CircleX, Clock3, MapPin, Router, ShieldCheck} from 'lucide-react';

function AddressStatus({address}) {
  const statuses = {
    connected: {label: 'Дом подключён', icon: CircleCheck},
    waiting: {label: 'В планах подключения', icon: Clock3},
    unavailable: {label: address.source === 'demo' ? 'Не подключён и пока не планируется' : 'Дом не подключён · планы не подтверждены', icon: CircleX},
    business_only: {label: 'Подключение для физлица не подтверждено', icon: CircleHelp},
    unknown: {label: 'Статус подключения не определён', icon: CircleHelp},
  };
  const status = statuses[address.status] || statuses.unknown;
  const Icon = status.icon;
  return <section className={`address-result address-result-${address.status}`} aria-label="Результат проверки адреса" role="status">
    <strong className="address-result-title"><Icon size={20} aria-hidden="true"/>{status.label}</strong>
    {(address.source !== 'official' || address.stale) && <p className="flow-note address-source">{address.source === 'official' ? `По сохранённым данным на ${new Date(address.checked_at).toLocaleDateString('ru-RU')}. Сейчас обновить статус не удалось.` : address.source === 'demo' ? 'Учебный пример. Реальный статус этого адреса не подтверждён.' : 'Пока не удалось подтвердить статус дома. Это не означает, что подключение невозможно.'}</p>}
  </section>;
}

export default function FlowControls({bundle, send, busy}) {
  const state = bundle?.state || {};
  const stage = state.stage;
  const [address, setAddress] = useState('');
  const [addressSuggestions, setAddressSuggestions] = useState([]);
  const [editedCandidatesRevision, setEditedCandidatesRevision] = useState(null);
  const [model, setModel] = useState('');
  const [weak, setWeak] = useState(false);
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [channel, setChannel] = useState('phone');
  const [code, setCode] = useState('');
  const [consent, setConsent] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  useEffect(() => {
    if (stage !== 'address' || address.trim().length < 3) {setAddressSuggestions([]); return;}
    const controller = new AbortController();
    const timer = setTimeout(() => {
      fetch(`/api/addresses/?q=${encodeURIComponent(address.trim())}&housing=${state.housing}`, {signal: controller.signal})
        .then(response => {if (!response.ok) throw new Error(); return response.json();})
        .then(data => setAddressSuggestions(data.items || []))
        .catch(() => {if (!controller.signal.aborted) setAddressSuggestions([]);});
    }, 300);
    return () => {clearTimeout(timer); controller.abort();};
  }, [address, stage, state.housing, bundle?.address_live_enabled]);
  useEffect(() => {if (state.phone) setPhone('+' + state.phone);}, [state.phone]);
  useEffect(() => {if (state.email) setEmail(state.email);}, [state.email]);
  useEffect(() => {setChannel(state.contact_channel || 'phone'); setCode('');}, [state.contact_channel]);
  useEffect(() => {setCooldown(state.retry_after || 0);}, [bundle?.revision]);
  useEffect(() => {if (cooldown > 0) {const timer = setTimeout(() => setCooldown(value => value - 1), 1000); return () => clearTimeout(timer);}}, [cooldown]);
  useEffect(() => {setConsent(false);}, [state.phone, state.email, channel, state.tariff?.key, state.address?.name]);
  const amount = value => new Intl.NumberFormat('ru-RU').format(value);
  const action = (name, value, extras = {}) => send(name, {value, ...extras});
  const normalized = phone.replace(/\D/g, '').replace(/^8/, '7');
  const phoneMatches = channel === (state.contact_channel || 'phone') && (channel === 'email' ? email.trim() === state.email : normalized === state.phone);
  const mailStatus = {pending: 'Письмо ожидает отправки.', sending: 'Отправка начата. Результат пока неизвестен.', accepted: 'Письмо принято почтовым сервером. Проверьте «Входящие» и «Спам».', failed: stage === 'done' ? 'Не удалось отправить письмо. Заявка сохранена.' : 'Почтовый сервер не принял письмо. Проверьте адрес и запросите новый код.', unknown: 'Результат отправки неизвестен. Проверьте почту; автоматического повтора не будет.'};
  if (bundle?.mail_sandbox) mailStatus.accepted = 'Письмо принято локальным тестовым ящиком. Во внешнюю почту оно не отправлялось.';
  const demoCode = bundle?.sms_mode === 'demo' ? [...(bundle.messages || [])].reverse().find(message => message.demo_code)?.demo_code : null;
  const addressOptions = state.address_candidates?.length && editedCandidatesRevision !== bundle?.revision ? state.address_candidates : addressSuggestions;

  return <div className="flow-controls" aria-busy={busy}>
    {state.address && <AddressStatus address={state.address}/>}
    {stage === 'welcome' && <div className="quick-replies"><button disabled={busy} onClick={() => send('start')}>Подключить интернет</button><button disabled={busy} onClick={() => send('router-topic')}>Проверить роутер</button></div>}
    {stage === 'housing' && <div className="quick-replies"><button disabled={busy} onClick={() => action('housing', 'flat')}>Квартира</button><button disabled={busy} onClick={() => action('housing', 'house')}>Частный дом</button></div>}
    {stage === 'address' && <section className="flow-panel">
      <form onSubmit={event => {event.preventDefault(); action('address', address);}}><label htmlFor="address-input">Адрес подключения</label><input id="address-input" value={address} onChange={event => {setAddress(event.target.value); setEditedCandidatesRevision(bundle.revision); setAddressSuggestions([]);}} maxLength={200} required placeholder="Улица и номер дома"/><button className="flow-primary" disabled={busy || !address.trim()}><MapPin size={16}/> Проверить адрес</button></form>
      {addressOptions.length > 0 && <><p className="flow-note">Возможно, вы имели в виду — выберите точный дом:</p><div className="address-examples">{addressOptions.map(item => <button disabled={busy} key={item.name} onClick={() => {setAddress(item.name); action('address', item.name);}}>{item.name}<small>{item.source === 'official' ? 'Справочник SkyNet' : 'Учебный пример'}</small></button>)}</div></>}
      <p className="flow-note">Запасные учебные примеры (включая список команды). Если официальный дом найден, используем его реальный статус:</p>
      <div className="address-examples">{bundle.addresses.filter(item => item.housing === state.housing && (!address.trim() || item.name.toLowerCase().includes(address.toLowerCase()))).slice(0, 6).map(item => <button disabled={busy} key={item.name} onClick={() => action('address', item.name)}>{item.name}<small>{{connected: 'Демо-список: подключён', waiting: 'Демо-список: ожидает', unavailable: 'Демо-список: не подключён'}[item.status]}</small></button>)}</div>
    </section>}
    {stage === 'needs' && <div className="needs-options">
      {[['basic', '1–2 человека', 'Общение, учёба и видео'], ['family', 'Семья, несколько устройств', 'Созвоны, фильмы и игры одновременно'], ['heavy', 'Большие загрузки', 'Тяжёлые файлы и максимум скорости']].map(([key, title, subtitle]) => <button disabled={busy} key={key} onClick={() => action('needs', key)}><strong>{title}</strong><small>{subtitle}</small><ArrowRight size={17}/></button>)}
    </div>}
    {stage === 'tariff' && <div className="tariff-list">{state.offers?.map((tariff, index) => <article className="tariff-card" key={tariff.key}>
      <div className="tariff-top"><span>{index === 0 ? 'Рекомендуемый вариант' : 'Альтернатива'}</span><span>{tariff.speed} Мбит/с</span></div><h3>{tariff.name}</h3><p className="tariff-price">{tariff.housing === 'house' ? 'от ' : ''}{amount(tariff.price)} ₽<small>/ месяц</small></p>
      {tariff.activation && <p className="flow-note">Для активации — внести {amount(tariff.activation)} ₽ на счёт.</p>}
      <p className="tariff-terms">{tariff.terms}</p><a href={tariff.source} target="_blank" rel="noreferrer">Условия на сайте SkyNet · {tariff.snapshot_date.split('-').reverse().join('.')}</a>
      <button className="flow-primary" disabled={busy} onClick={() => action('tariff', tariff.key)}>Выбрать {tariff.speed} Мбит/с <ArrowRight size={16}/></button>
    </article>)}</div>}
    {stage === 'router' && <section className="flow-panel"><form onSubmit={event => {event.preventDefault(); action('router', model || 'Не знаю модель', {weak});}}>
      <label htmlFor="router-model">Модель вашего роутера</label><input id="router-model" value={model} onChange={event => setModel(event.target.value)} maxLength={120} placeholder="Например, TP-Link TL-WR841N"/>
      <div className="router-examples">{['TP-Link TL-WR841N', 'Cudy WR3000', 'Не знаю модель', 'Роутера нет'].map(item => <button type="button" key={item} onClick={() => setModel(item)}>{item}</button>)}</div>
      <label className="check-row"><input type="checkbox" checked={weak} onChange={event => setWeak(event.target.checked)}/><span>В дальних комнатах слабый Wi-Fi</span></label>
      <button className="flow-primary" disabled={busy}><Router size={16}/> Проверить роутер</button>
    </form></section>}
    {stage === 'equipment' && <section className="equipment-list">{state.router?.source && <a className="flow-note" href={state.router.source} target="_blank" rel="noreferrer">Источник характеристик роутера</a>}{state.equipment_options?.map(item => <article className="equipment-card" key={item.key}><h3>{item.name}</h3><p>{item.description}</p><strong>{amount(item.price)} ₽ <small>однократно</small></strong><a href={item.source} target="_blank" rel="noreferrer">Источник: каталог SkyNet</a><button disabled={busy} onClick={() => action('equipment', item.key)}>Добавить в комплект</button></article>)}<button className="flow-secondary" disabled={busy} onClick={() => action('equipment', 'own')}>Продолжить со своим роутером</button></section>}
    {['contact', 'confirm', 'done'].includes(stage) && <section className="order-summary"><p className="eyebrow">ВАШ ВЫБОР</p><strong>{state.address?.name}</strong><p>{state.tariff ? `${state.tariff.name} · ${amount(state.tariff.price)} ₽/мес.` : 'Запрос на проверку / уведомление'}</p>{state.equipment && <p>{state.equipment.name} · {amount(state.equipment.price)} ₽ однократно</p>}{state.tariff?.activation && <p>Внесение на счёт для активации: {amount(state.tariff.activation)} ₽</p>}{state.tariff && <small>{state.tariff.terms}</small>}{stage !== 'done' && <button className="text-button" disabled={busy} onClick={() => send('edit-address')}>Изменить адрес и подбор</button>}</section>}
    {['contact', 'confirm'].includes(stage) && <section className="flow-panel contact-form"><p className="flow-note">Заявка тестовая, в SkyNet не передаётся. {bundle.mail_sandbox ? 'Локальная песочница: письма остаются в тестовом ящике на этом компьютере, SMS не отправляется.' : 'SMS — демо; письма на email отправляются по-настоящему при настроенном SMTP.'}</p>
      <div className="quick-replies" role="group" aria-label="Куда отправить код"><button aria-pressed={channel === 'phone'} disabled={busy} onClick={() => {setChannel('phone'); setCode('');}}>Телефон · демо</button><button aria-pressed={channel === 'email'} disabled={busy} onClick={() => {setChannel('email'); setCode('');}}>Email · реальный код</button></div>
      {channel === 'phone' ? <><label htmlFor="contact-phone">Телефон для связи</label><input id="contact-phone" type="tel" autoComplete="off" value={phone} onChange={event => {setPhone(event.target.value); setConsent(false);}} maxLength={24} placeholder="+7 900 000-00-00"/><p className="flow-note">Для письма с выбранным комплектом выберите и подтвердите email.</p></> : <><label htmlFor="contact-email">Email для кода и выбранного комплекта</label><input id="contact-email" type="email" autoComplete="email" value={email} onChange={event => {setEmail(event.target.value); setConsent(false);}} maxLength={254} placeholder="you@example.ru"/><p className="flow-note">Используйте свою почту. После сохранения комплект придёт вам и менеджеру.{!bundle.email_available && ' Отправка пока не настроена администратором.'}</p></>}
      {!(state.verified && phoneMatches) && <button className="flow-primary" disabled={busy || (channel === 'phone' ? normalized.length !== 11 : !bundle.email_available || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) || cooldown > 0} onClick={async () => {if (await action('request-code', channel === 'phone' ? phone : email, {channel})) setCode('');}}>{cooldown > 0 ? `Повторить через ${cooldown} с` : channel === 'phone' ? 'Получить демо-код' : 'Отправить код на email'}</button>}
      {channel === 'email' && phoneMatches && bundle.mail_status?.code && <p className="flow-note" role="status">{mailStatus[bundle.mail_status.code]}</p>}
      {(channel === 'phone' ? state.phone : state.email) && !state.verified && phoneMatches && <form onSubmit={event => {event.preventDefault(); action('verify-code', code);}}>
        {channel === 'phone' && demoCode && <p className="flow-note demo-code" id="demo-code-hint">Ваш демо-код: <strong>{demoCode}</strong>. Введите его ниже. Настоящее SMS не отправлялось.</p>}
        <label htmlFor="sms-code">Код подтверждения</label><input id="sms-code" aria-describedby={channel === 'phone' && demoCode ? 'demo-code-hint' : undefined} value={code} onChange={event => setCode(event.target.value.replace(/\D/g, ''))} inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="6 цифр"/><button className="flow-primary" disabled={busy || code.length !== 6}>{channel === 'phone' ? 'Подтвердить номер' : 'Подтвердить email'}</button>
      </form>}
      {state.verified && phoneMatches && <><p className="verified"><Check size={17}/> {channel === 'email' ? 'Email подтверждён' : 'Номер подтверждён в демо-режиме'}</p><label className="check-row"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)}/><span>Я даю <a href={bundle.consent_url} target="_blank" rel="noreferrer">согласие на обработку персональных данных</a>. В этом прототипе сохраняется только тестовая заявка.{channel === 'email' ? ' Сохранить выбор и отправить его мне и менеджеру по почте.' : ' Отправить выбор и контакт менеджеру по почте, если отправка настроена.'}</span></label><button className="flow-primary" disabled={busy || !consent} onClick={() => send('application', {consent: true})}><ShieldCheck size={17}/> Сохранить тестовую заявку</button></>}
    </section>}
    {stage === 'done' && <div className="application-success"><span><Check size={25}/></span><h3>Тестовая заявка сохранена</h3><p>№ {state.application_id?.slice(0, 8).toUpperCase()}</p><small>Результат сохранён в базе прототипа.<br/>В SkyNet заявка не отправлялась.</small>{bundle.mail_status?.receipt && <p className="flow-note" role="status">Ваш комплект: {mailStatus[bundle.mail_status.receipt]}</p>}{bundle.mail_status?.manager && <p className="flow-note" role="status">Письмо менеджеру: {mailStatus[bundle.mail_status.manager]}</p>}{bundle.email_available && !bundle.manager_mail_available && <p className="flow-note">Письмо менеджеру не отправлено: адрес менеджера пока не настроен.</p>}</div>}
  </div>;
}
