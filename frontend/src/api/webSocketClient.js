// src/api/webSocketClient.js

import { io } from 'socket.io-client';
import { getToken } from '../utils/storage';
import { logWebSocketError } from '../utils/errorLogger';

// --- CHANGE: Use import.meta.env for the WebSocket URL ---
const SOCKET_URL = import.meta.env.VITE_SOCKET_URL || 'http://localhost:5000';

class WebSocketService {
  socket;

  connect() {
    // Connect only if there is no existing socket or it's disconnected
    if (!this.socket || !this.socket.connected) {
      // Get authentication token from secure storage
      const token = getToken();
      
      // Configure socket with authentication
      const socketOptions = {
        reconnection: true,
        reconnectionAttempts: 5,
        reconnectionDelay: 2000,
        reconnectionDelayMax: 10000,
        timeout: 20000,
        transports: ['websocket', 'polling'],
      };

      // Add authentication if token exists
      if (token) {
        socketOptions.auth = {
          token: token,
        };
        socketOptions.extraHeaders = {
          Authorization: `Bearer ${token}`,
        };
      }

      this.socket = io(SOCKET_URL, socketOptions);

      this.socket.on('connect', () => {
        console.log('✅ WebSocket connected with ID:', this.socket.id);
      });

      this.socket.on('disconnect', (reason) => {
        console.log('❌ WebSocket disconnected:', reason);
        if (reason === 'io server disconnect') {
          // Server disconnected the socket, try to reconnect manually
          this.socket.connect();
        }
      });

      this.socket.on('connect_error', (error) => {
        logWebSocketError(error, 'connect_error');
        console.error('WebSocket connection error:', error);
        
        // If authentication failed, clear token and redirect to login
        if (error.message?.includes('authentication') || error.message?.includes('401')) {
          console.warn('WebSocket authentication failed, redirecting to login...');
          if (window.location.pathname !== '/login') {
            window.location.href = '/login';
          }
        }
      });

      // Handle authentication errors
      this.socket.on('unauthorized', (error) => {
        logWebSocketError(error, 'unauthorized');
        console.error('WebSocket unauthorized:', error);
        if (window.location.pathname !== '/login') {
          window.location.href = '/login';
        }
      });
    }
  }

  disconnect() {
    if (this.socket) {
      this.socket.disconnect();
    }
  }

  // A generic listener
  on(eventName, callback) {
    if (this.socket) {
      this.socket.on(eventName, callback);
    }
  }

  // A generic emitter
  emit(eventName, data) {
    if (this.socket) {
      this.socket.emit(eventName, data);
    }
  }
  
  // Remove a specific listener (do not wipe all subscribers for the event)
  off(eventName, callback) {
    if (this.socket) {
      if (callback) {
        this.socket.off(eventName, callback);
      } else {
        this.socket.off(eventName);
      }
    }
  }
}

// Export a single instance of the service
const webSocketClient = new WebSocketService();
export default webSocketClient;