// Tests for the custom hooks: useApiCall (loading/error/success states)
// and useWebSocket (connection state, emit, listener registration).
import { renderHook, act, waitFor } from '@testing-library/react';

import useApiCall from './useApiCall';
import useWebSocket from './useWebSocket';
import webSocketClient from '../api/webSocketClient';
import { io } from 'socket.io-client';

// Fire the most recently registered callback for an event (the hook
// re-registers listeners on every render, so the last one is the live one).
const lastHandlerFor = (socket, event) => {
  const calls = socket.on.mock.calls.filter(([e]) => e === event);
  return calls[calls.length - 1][1];
};

describe('useApiCall', () => {
  test('exposes data on success and loading transitions', async () => {
    const api = jest.fn().mockResolvedValue({ data: { value: 42 } });
    const { result } = renderHook(() => useApiCall(api));

    expect(result.current.loading).toBe(false);

    let promise;
    act(() => {
      promise = result.current.execute('arg1');
    });
    expect(result.current.loading).toBe(true);

    const data = await promise;
    expect(data).toEqual({ value: 42 });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual({ value: 42 });
    expect(result.current.error).toBeNull();
    expect(api).toHaveBeenCalledWith('arg1');
  });

  test('extracts error message from response body and rethrows', async () => {
    const api = jest.fn().mockRejectedValue({
      response: { data: { message: 'Machine is offline' } },
    });
    const { result } = renderHook(() => useApiCall(api));

    let thrown;
    await act(async () => {
      try {
        await result.current.execute();
      } catch (e) {
        thrown = e;
      }
    });
    expect(thrown).toBeDefined();
    expect(result.current.error).toBe('Machine is offline');
    expect(result.current.loading).toBe(false);
  });

  test('falls back to err.message then generic message', async () => {
    const api = jest.fn().mockRejectedValue(new Error('boom'));
    const { result } = renderHook(() => useApiCall(api));
    await act(async () => {
      try {
        await result.current.execute();
      } catch {
        /* expected */
      }
    });
    expect(result.current.error).toBe('boom');

    const api2 = jest.fn().mockRejectedValue('string-error');
    const { result: r2 } = renderHook(() => useApiCall(api2));
    await act(async () => {
      try {
        await r2.current.execute();
      } catch {
        /* expected */
      }
    });
    expect(r2.current.error).toBe('An error occurred');
  });

  test('reset clears data and error', async () => {
    const api = jest.fn().mockResolvedValueOnce({ data: 1 }).mockRejectedValueOnce(new Error('x'));
    const { result } = renderHook(() => useApiCall(api));

    await act(async () => {
      await result.current.execute();
    });
    act(() => {
      result.current.reset();
    });
    expect(result.current.data).toBeNull();
    expect(result.current.error).toBeNull();
  });
});

describe('useWebSocket', () => {
  test('connects, registers handlers, and tracks connection state', () => {
    const handler = jest.fn();
    const { result, unmount } = renderHook(() => useWebSocket({ new_alert: handler }));

    const socket = io.__lastSocket.current;
    // lifecycle + custom handlers registered through the service
    const events = socket.on.mock.calls.map(([e]) => e);
    expect(events).toContain('connect');
    expect(events).toContain('disconnect');
    expect(events).toContain('new_alert');

    // simulate the socket coming online
    expect(result.current.isConnected).toBe(false);
    act(() => {
      lastHandlerFor(socket, 'connect')();
    });
    expect(result.current.isConnected).toBe(true);

    // simulate disconnect using the latest registered handler
    act(() => {
      lastHandlerFor(socket, 'disconnect')('transport close');
    });
    expect(result.current.isConnected).toBe(false);

    // NOTE: the hook effect calls connect() on every render; while the fake
    // socket reports connected=false the service legitimately creates a fresh
    // socket, so the live socket at emit time is the latest one.
    const liveSocket = io.__lastSocket.current;
    act(() => {
      result.current.emit('ack', 1);
    });
    expect(liveSocket.emit).toHaveBeenCalledWith('ack', 1);

    unmount();
    // every registered custom handler is removed on unmount
    const offs = io.__lastSocket.current.off.mock.calls.map(([e]) => e);
    expect(offs).toContain('new_alert');
    expect(offs).toContain('connect');
    expect(offs).toContain('disconnect');
  });

  test('the singleton service exists and disconnects cleanly', () => {
    webSocketClient.connect();
    const socket = io.__lastSocket.current;
    expect(socket).toBeDefined();
    webSocketClient.disconnect();
    expect(socket.disconnect).toHaveBeenCalled();
  });
});
