// src/api/apiClient.js

import axios from 'axios';
import { store } from '../app/store';

// Create a pre-configured instance of axios
const apiClient = axios.create({
  // Use import.meta.env for Vite environment variables
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add JWT token to headers
apiClient.interceptors.request.use(
  (config) => {
    // Get token from Redux store or localStorage
    const state = store.getState();
    const token = state.auth?.token || localStorage.getItem('token');
    
    if (config.url?.startsWith('/demo/')) {
      delete config.headers.Authorization;
    } else if (token) {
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
    // Expired sessions return to guest mode, never navigate to the login route.
    const sent = error.config?.headers?.Authorization;
    const token = store.getState().auth?.token || localStorage.getItem('token');
    if (error.response?.status === 401 && token && sent === `Bearer ${token}`) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      store.dispatch({type:'auth/sessionExpired'});
    }
    return Promise.reject(error);
  }
);

export default apiClient;