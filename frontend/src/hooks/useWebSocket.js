// src/hooks/useWebSocket.js

import { useEffect, useState, useCallback, useRef } from 'react';
import webSocketClient from '../api/webSocketClient';

/**
 * Manage WebSocket listeners without clearing handlers registered by other components.
 * @param {Object} eventHandlers - map of event name -> handler
 */
const useWebSocket = (eventHandlers) => {
  const [isConnected, setIsConnected] = useState(webSocketClient.socket?.connected || false);
  const handlersRef = useRef(eventHandlers);
  handlersRef.current = eventHandlers;

  useEffect(() => {
    webSocketClient.connect();

    const onConnect = () => setIsConnected(true);
    const onDisconnect = () => setIsConnected(false);

    webSocketClient.on('connect', onConnect);
    webSocketClient.on('disconnect', onDisconnect);

    const boundHandlers = {};
    const current = handlersRef.current || {};
    Object.keys(current).forEach((eventName) => {
      const handler = (...args) => {
        const latest = handlersRef.current?.[eventName];
        if (typeof latest === 'function') {
          latest(...args);
        }
      };
      boundHandlers[eventName] = handler;
      webSocketClient.on(eventName, handler);
    });

    return () => {
      webSocketClient.off('connect', onConnect);
      webSocketClient.off('disconnect', onDisconnect);
      Object.entries(boundHandlers).forEach(([eventName, handler]) => {
        webSocketClient.off(eventName, handler);
      });
    };
    // Stabilize on keys only — handlers read via ref
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Object.keys(eventHandlers || {}).sort().join('|')]);

  const emit = useCallback((eventName, data) => {
    webSocketClient.emit(eventName, data);
  }, []);

  return { isConnected, emit };
};

export default useWebSocket;
