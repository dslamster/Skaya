import React from 'react';
import {createRoot} from 'react-dom/client';
import '@fontsource-variable/manrope';
import '../styles.css';
import './styles.css';
import AdminApp from './AdminApp.jsx';

createRoot(document.getElementById('root')).render(<AdminApp/>);
