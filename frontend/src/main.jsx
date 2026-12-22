// src/main.jsx

import React from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import { Provider } from 'react-redux';
import { PersistGate } from 'redux-persist/integration/react';
import { store, persistor } from './app/store';
import ErrorBoundary from './components/common/ErrorBoundary';
import App from './App.jsx';
import { Box, CircularProgress, Typography } from '@mui/material';
import { initializeErrorLogging } from './utils/errorLogger';
import { initializeCsrfToken } from './utils/csrf';
import performanceMonitor from './utils/performanceMonitor';

// Initialize error logging service
initializeErrorLogging();

// Initialize CSRF token protection
initializeCsrfToken();

// Initialize performance monitoring
performanceMonitor.init();

const LoadingScreen = () => (
  <Box
    sx={{
      display: 'flex',
      flexDirection: 'column',
      justifyContent: 'center',
      alignItems: 'center',
      minHeight: '100vh',
      backgroundColor: '#000000',
      gap: 2,
    }}
  >
    <CircularProgress sx={{ color: '#8BC34A' }} size={60} />
    <Typography variant="body1" sx={{ color: '#8BC34A' }}>
      Loading Dashboard...
    </Typography>
  </Box>
);

const showSafeFatalError = (element, message) => {
  // Avoid innerHTML with untrusted error text (XSS)
  element.replaceChildren();
  const wrapper = document.createElement('div');
  wrapper.style.cssText = 'padding:20px;color:#f44336;background:#000;min-height:100vh;font-family:sans-serif;';
  const title = document.createElement('h1');
  title.textContent = 'Application failed to start';
  const detail = document.createElement('p');
  detail.textContent = String(message || 'Unknown error');
  const hint = document.createElement('p');
  hint.textContent = 'Check the browser console (F12) for details.';
  wrapper.append(title, detail, hint);
  element.appendChild(wrapper);
};

const rootElement = document.getElementById('root');
if (!rootElement) {
  console.error('Root element not found!');
  const fallback = document.createElement('h1');
  fallback.style.color = 'red';
  fallback.textContent = 'Root element not found!';
  document.body.replaceChildren(fallback);
} else {
  try {
    const root = ReactDOM.createRoot(rootElement);
    root.render(
      <React.StrictMode>
        <ErrorBoundary>
          <Provider store={store}>
            <PersistGate loading={<LoadingScreen />} persistor={persistor}>
              <App />
            </PersistGate>
          </Provider>
        </ErrorBoundary>
      </React.StrictMode>
    );
  } catch (error) {
    console.error('Fatal error in main.jsx:', error);
    showSafeFatalError(rootElement, 'A fatal startup error occurred.');
  }
}
