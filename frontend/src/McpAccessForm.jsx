import React, {useState} from 'react';

export default function McpAccessForm({bundle, busy, send, close}) {
  const [email, setEmail] = useState('');
  const status = bundle.mail_status?.mcp_access;
  return <section className="flow-panel mcp-access" aria-label="Доступ к Скае по MCP">
    <h3>Ская в вашем ИИ-агенте</h3>
    <p>Пришлю адрес сервера и личный ключ на 7 дней. Он открывает этот диалог: можно продолжить подбор и оформить тестовую заявку.</p>
    <form onSubmit={async event => {event.preventDefault(); await send('mcp-access', {value: email});}}>
      <label htmlFor="mcp-email">Email для доступа</label>
      <input id="mcp-email" type="email" autoComplete="email" maxLength={254} required value={email} onChange={event => setEmail(event.target.value)}/>
      <p>Отправляя доступ, вы разрешаете подключённому агенту работать с текущим диалогом. Храните ключ как пароль.</p>
      <button className="flow-primary" type="submit" disabled={busy || !bundle.mcp_available}>Отправить доступ на почту</button>
    </form>
    {status && <p role="status">{({accepted: 'Письмо принято почтовым сервером. Проверьте входящие и спам.', pending: 'Письмо ожидает отправки.', sending: 'Письмо отправляется.', failed: 'Не удалось отправить письмо. Попробуйте позже.', unknown: 'Результат отправки пока неизвестен. Проверьте почту перед повтором.'})[status] || 'Проверьте почту.'}{bundle.mail_sandbox ? ' Локально письмо находится в тестовом почтовом ящике.' : ''}</p>}
    {!bundle.mcp_available && <p>Отправка доступа пока не настроена.</p>}
    <button type="button" className="text-button" onClick={close}>Продолжить на сайте</button>
  </section>;
}
