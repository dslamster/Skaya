import React, {useEffect, useState} from 'react';
import {ArrowRight, Check, MapPin, Router, ShieldCheck} from 'lucide-react';

export default function FlowControls({bundle, send, busy}) {
  const state = bundle?.state || {};
  const stage = state.stage;
  const [address, setAddress] = useState('');
  const [model, setModel] = useState('');
  const [weak, setWeak] = useState(false);
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [consent, setConsent] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  useEffect(() => {if (state.phone) setPhone('+' + state.phone);}, [state.phone]);
  useEffect(() => {setCooldown(state.retry_after || 0);}, [bundle?.revision]);
  useEffect(() => {if (cooldown > 0) {const timer = setTimeout(() => setCooldown(value => value - 1), 1000); return () => clearTimeout(timer);}}, [cooldown]);
  useEffect(() => {setConsent(false);}, [state.phone, state.tariff?.key, state.address?.name]);
  const amount = value => new Intl.NumberFormat('ru-RU').format(value);
  const action = (name, value, extras = {}) => send(name, {value, ...extras});
  const normalized = phone.replace(/\D/g, '').replace(/^8/, '7');
  const phoneMatches = normalized === state.phone;
  const demoCode = bundle?.sms_mode === 'demo' ? [...(bundle.messages || [])].reverse().find(message => message.demo_code)?.demo_code : null;

  return <div className="flow-controls" aria-busy={busy}>
    {stage === 'welcome' && <div className="quick-replies"><button disabled={busy} onClick={() => send('start')}>Подключить интернет</button><button disabled={busy} onClick={() => send('router-topic')}>Проверить роутер</button></div>}
    {stage === 'housing' && <div className="quick-replies"><button disabled={busy} onClick={() => action('housing', 'flat')}>Квартира</button><button disabled={busy} onClick={() => action('housing', 'house')}>Частный дом</button></div>}
    {stage === 'address' && <section className="flow-panel">
      <form onSubmit={event => {event.preventDefault(); action('address', address);}}><label htmlFor="address-input">Адрес подключения</label><input id="address-input" value={address} onChange={event => setAddress(event.target.value)} maxLength={200} required placeholder="Улица и номер дома"/><button className="flow-primary" disabled={busy || !address.trim()}><MapPin size={16}/> Проверить адрес</button></form>
      <p className="flow-note">Учебные адреса — выберите пример или введите свой:</p>
      <div className="address-examples">{bundle.addresses.filter(item => item.housing === state.housing).map(item => <button disabled={busy} key={item.name} onClick={() => action('address', item.name)}>{item.name}<small>{{connected: 'Учебный: подключён', waiting: 'Учебный: ожидает', unavailable: 'Учебный: не подключён'}[item.status]}</small></button>)}</div>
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
    {['contact', 'confirm'].includes(stage) && <section className="flow-panel contact-form"><p className="flow-note">Только тестовые данные. SMS не отправляется, заявку SkyNet не получит.</p><label htmlFor="contact-phone">Телефон для связи</label><input id="contact-phone" type="tel" autoComplete="off" value={phone} onChange={event => {setPhone(event.target.value); setConsent(false);}} maxLength={24} placeholder="+7 900 000-00-00"/>
      {!(state.verified && phoneMatches) && <button className="flow-primary" disabled={busy || normalized.length !== 11 || cooldown > 0} onClick={() => action('request-code', phone)}>{cooldown > 0 ? `Повторить через ${cooldown} с` : 'Получить демо-код'}</button>}
      {state.phone && !state.verified && phoneMatches && <form onSubmit={event => {event.preventDefault(); action('verify-code', code);}}>
        {demoCode && <p className="flow-note demo-code" id="demo-code-hint">Ваш демо-код: <strong>{demoCode}</strong>. Введите его ниже. Настоящее SMS не отправлялось.</p>}
        <label htmlFor="sms-code">Код подтверждения</label><input id="sms-code" aria-describedby={demoCode ? 'demo-code-hint' : undefined} value={code} onChange={event => setCode(event.target.value.replace(/\D/g, ''))} inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="6 цифр"/><button className="flow-primary" disabled={busy || code.length !== 6}>Подтвердить номер</button>
      </form>}
      {state.verified && phoneMatches && <><p className="verified"><Check size={17}/> Номер подтверждён в демо-режиме</p><label className="check-row"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)}/><span>Я даю <a href={bundle.consent_url} target="_blank" rel="noreferrer">согласие на обработку персональных данных</a>. В этом прототипе сохраняется только тестовая заявка.</span></label><button className="flow-primary" disabled={busy || !consent} onClick={() => send('application', {consent: true})}><ShieldCheck size={17}/> Сохранить тестовую заявку</button></>}
    </section>}
    {stage === 'done' && <div className="application-success"><span><Check size={25}/></span><h3>Тестовая заявка сохранена</h3><p>№ {state.application_id?.slice(0, 8).toUpperCase()}</p><small>Результат сохранён в базе прототипа.<br/>В SkyNet заявка не отправлялась.</small></div>}
  </div>;
}
