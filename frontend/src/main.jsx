import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';

function App() {
  const [status, setStatus] = useState('Проверяем соединение…');
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 8000);
    fetch('/api/health/', {signal: controller.signal})
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(data => {
        if (data.status !== 'ok') throw new Error('Unexpected status');
        if (active) setStatus('Сервер и база данных доступны');
      })
      .catch(() => { if (active) setStatus('Сервер или база данных недоступны'); })
      .finally(() => clearTimeout(timeout));
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, []);
  return <main><h1>Ская — локальная песочница</h1><p role="status">{status}</p></main>;
}

createRoot(document.getElementById('root')).render(<App />);
