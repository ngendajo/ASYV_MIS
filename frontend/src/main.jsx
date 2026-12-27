import React from 'react';
import {createRoot} from 'react-dom/client';
import App from './App.jsx';
import './styles.css';
import './theme.jsx';
import './chartHoverLabels.js';
import {api} from './api';
// Count document loads once, outside React's render and navigation cycles.
api('visits/load/', {method:'POST'}).catch(()=>{});
createRoot(document.getElementById('root')).render(<App />);
