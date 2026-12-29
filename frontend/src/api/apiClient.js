// src/api/apiClient.js

import axios from 'axios';
import { isOfflineReplay } from './offlineMode';
import { store } from '../app/store';

// Create a pre-configured instance of axios
const apiClient = axios.create({
  // Use import.meta.env for Vite environment variables
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api',
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add JWT token to headers
apiClient.interceptors.request.use(
  (config) => {
    if (isOfflineReplay()) {
      if ((config.method || 'get').toLowerCase() !== 'get' || !String(config.url).startsWith('/') || String(config.url).startsWith('//')) {
        return Promise.reject(new Error('Offline replay is read-only'));
      }
      config.baseURL = 'http://127.0.0.1:15003/api';
      config.timeout = 8000;
      config.headers.delete?.('Authorization');
      return config;
    }
    // Get token from Redux store or localStorage
    const state = store.getState();
    const token = state.auth?.token || localStorage.getItem('token');
    
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor to handle 401 errors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Clear auth state and redirect to login
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      store.dispatch?.({ type: 'auth/clearSession' });
      
      // A read-only guest must remain on the dashboard. The explicit Login
      // action remains available; protected API requests still fail closed.
    }
    
    return Promise.reject(error);
  }
);

export default apiClient;