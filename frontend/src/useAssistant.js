import {useEffect, useRef, useState} from 'react';

export default function useAssistant(open) {
  const [bundle, setBundle] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const pending = useRef(false);
  async function request(path, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 25000);
    try {
      const response = await fetch(path, {...options, credentials: 'same-origin', signal: controller.signal});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (data.state) setBundle(data);
        throw new Error(data.error || 'Сервис недоступен. Обновите состояние диалога.');
      }
      return data;
    } catch (failure) {
      throw new Error(failure.name === 'AbortError' ? 'Ответ задерживается. Обновите состояние — действие могло завершиться.' : failure.message);
    } finally {clearTimeout(timer);}
  }
  async function load() {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError('');
    try {setBundle(await request('/api/session/'));}
    catch (failure) {setError(failure.message);}
    finally {pending.current = false; setBusy(false);}
  }
  useEffect(() => {if (open && !bundle) load();}, [open]);
  async function send(action, data = {}) {
    if (pending.current) return false;
    pending.current = true; setBusy(true); setError('');
    try {
      const current = bundle || await request('/api/session/');
      const token = document.cookie.split('; ').find(value => value.startsWith('csrftoken='))?.split('=')[1];
      const updated = await request('/api/event/', {method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': decodeURIComponent(token || ''),
      }, body: JSON.stringify({action, data, revision: current.revision})});
      setBundle(updated);
      return true;
    } catch (failure) {setError(failure.message); return false;}
    finally {pending.current = false; setBusy(false);}
  }
  return {bundle, busy, error, send, load};
}
