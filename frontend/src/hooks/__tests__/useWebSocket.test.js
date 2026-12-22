/**
 * @jest-environment jsdom
 */
import { renderHook, cleanup } from '@testing-library/react';
import useWebSocket from '../useWebSocket';

const listeners = {};

jest.mock('../../api/webSocketClient', () => ({
  __esModule: true,
  default: {
    socket: { connected: false },
    connect: jest.fn(),
    on: jest.fn((event, cb) => {
      listeners[event] = listeners[event] || [];
      listeners[event].push(cb);
    }),
    off: jest.fn((event, cb) => {
      if (!listeners[event]) return;
      if (cb) {
        listeners[event] = listeners[event].filter((fn) => fn !== cb);
      } else {
        delete listeners[event];
      }
    }),
    emit: jest.fn(),
  },
}));

afterEach(() => {
  cleanup();
  Object.keys(listeners).forEach((k) => delete listeners[k]);
});

test('removes only its own listeners on unmount', () => {
  const handlerA = jest.fn();
  const handlerB = jest.fn();
  const { unmount } = renderHook(() => useWebSocket({ new_data: handlerA }));
  // Simulate another subscriber remaining in map
  listeners.new_data = listeners.new_data || [];
  listeners.new_data.push(handlerB);
  unmount();
  const webSocketClient = require('../../api/webSocketClient').default;
  expect(webSocketClient.off).toHaveBeenCalled();
  // Specific callback form preferred
  const offCalls = webSocketClient.off.mock.calls.filter((c) => c[0] === 'new_data');
  expect(offCalls.some((c) => typeof c[1] === 'function')).toBe(true);
});
