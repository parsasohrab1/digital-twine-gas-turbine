// Tests for the API client layer: base client (interceptors), the thin API
// modules, and the WebSocket service.

jest.mock('../app/store', () => {
  const state = { auth: { token: null } };
  return {
    __setState: (s) => Object.assign(state, s),
    store: { getState: () => state, dispatch: jest.fn() },
  };
});

const { __setState } = require('../app/store');

describe('apiClient', () => {
  let apiClient;
  let requestFulfilled;
  let responseRejected;

  beforeEach(() => {
    jest.resetModules();
    localStorage.clear();
    apiClient = require('./apiClient').default;
    requestFulfilled = apiClient.interceptors.request.handlers[0].fulfilled;
    responseRejected = apiClient.interceptors.response.handlers[0].rejected;
  });

  test('baseURL comes from env or default', () => {
    expect(apiClient.defaults.baseURL).toBe('/api');
  });

  test('request interceptor attaches Bearer token from auth state', () => {
    const { __setState: setState } = require('../app/store');
    setState({ auth: { token: 'jwt-abc' } });
    const config = { headers: {} };
    const out = requestFulfilled(config);
    expect(out.headers.Authorization).toBe('Bearer jwt-abc');
  });

  test('request interceptor falls back to localStorage token', () => {
    __setState({ auth: { token: null } });
    localStorage.setItem('token', 'jwt-local');
    const config = { headers: {} };
    const out = requestFulfilled(config);
    expect(out.headers.Authorization).toBe('Bearer jwt-local');
  });

  test('request interceptor passes through errors', async () => {
    await expect(responseRejected !== undefined).toBe(true);
    const err = new Error('network');
    const reqRejected = apiClient.interceptors.request.handlers[0].rejected;
    await expect(reqRejected(err)).rejects.toBe(err);
  });

  test('401 response clears credentials and rejects', async () => {
    localStorage.setItem('token', 't');
    localStorage.setItem('user', 'u');
    const { __setState: setState, store } = require('../app/store');
    setState({auth:{token:'t'}});
    const error = { response: { status: 401 }, config:{headers:{Authorization:'Bearer t'}} };
    await expect(responseRejected(error)).rejects.toBe(error);
    expect(localStorage.getItem('token')).toBeNull();
    expect(localStorage.getItem('user')).toBeNull();
    expect(store.dispatch).toHaveBeenCalledWith({type:'auth/sessionExpired'});
    expect(window.location.pathname).not.toBe('/login');
  });

  test('demo request never carries the auth token and a guest 401 does not clear active session', async () => {
    const { __setState: setState, store } = require('../app/store');
    setState({auth:{token:'new'}});
    const result = requestFulfilled({url:'/demo/dvr',headers:{Authorization:'Bearer old'}});
    expect(result.headers.Authorization).toBeUndefined();
    const error = {response:{status:401},config:{headers:{Authorization:'Bearer old'}}};
    await expect(responseRejected(error)).rejects.toBe(error);
    expect(store.dispatch).not.toHaveBeenCalled();
  });

  test('non-401 response errors are rejected unchanged', async () => {
    const error = { response: { status: 500 } };
    await expect(responseRejected(error)).rejects.toBe(error);
    expect(localStorage.getItem('token')).toBeNull(); // nothing cleared
  });
});

describe('thin API modules', () => {
  beforeEach(() => {
    jest.resetModules();
    jest.mock('./apiClient', () => {
      const instance = {
        get: jest.fn(() => Promise.resolve({ data: {} })),
        post: jest.fn(() => Promise.resolve({ data: {} })),
      };
      return { __esModule: true, default: instance };
    });
  });

  const load = async (path, names) => {
    const mod = await import(path);
    const client = (await import('./apiClient')).default;
    return { mod, client, names };
  };

  test('analysisApi posts to /analysis/query with params', async () => {
    const { mod, client } = await load('./analysisApi');
    mod.getAnalysisData({ analysis_type: 'trend', sensor1: 'Vibration' });
    expect(client.post).toHaveBeenCalledWith('/analysis/query', {
      analysis_type: 'trend',
      sensor1: 'Vibration',
    });
  });

  test('controlApi uses /control endpoints', async () => {
    const { mod, client } = await load('./controlApi');
    mod.getControlStatus();
    mod.updateControlSettings({ controlMode: 'manual' });
    expect(client.get).toHaveBeenCalledWith('/control/status');
    expect(client.post).toHaveBeenCalledWith('/control/settings', { controlMode: 'manual' });
  });

  test('predictionApi exposes RUL and RTO suggestion endpoints', async () => {
    const { mod, client } = await load('./predictionApi');
    mod.getLatestRul();
    mod.getLatestRtoSuggestion();
    expect(client.get).toHaveBeenCalledWith('/predict/rul');
    expect(client.get).toHaveBeenCalledWith('/rto/suggestion');
  });

  test('rtmApi fetches overview and historical data with range param', async () => {
    const { mod, client } = await load('./rtmApi');
    mod.getSystemStatus();
    mod.getHistoricalData('-1h');
    expect(client.get).toHaveBeenCalledWith('/status/overview');
    expect(client.get).toHaveBeenCalledWith('/data/get_live_data', { params: { start: '-1h' } });
  });

  test('rtoApi fetches suggestion and efficiency history', async () => {
    const { mod, client } = await load('./rtoApi');
    mod.getLatestRtoSuggestion();
    mod.getEfficiencyHistory();
    expect(client.get).toHaveBeenCalledWith('/rto/suggestion');
    expect(client.get).toHaveBeenCalledWith('/rto/efficiency_history');
  });
});

describe('webSocketClient', () => {
  beforeEach(() => {
    jest.resetModules();
    const { io } = require('socket.io-client');
    io.mockClear();
    if (io.__lastSocket) io.__lastSocket.current = null;
  });

  test('connect creates one socket and registers lifecycle handlers', () => {
    const { io } = require('socket.io-client');
    const webSocketClient = require('./webSocketClient').default;

    webSocketClient.connect();
    expect(io).toHaveBeenCalledTimes(1);
    const socket = io.__lastSocket.current;
    expect(socket.on).toHaveBeenCalledWith('connect', expect.any(Function));
    expect(socket.on).toHaveBeenCalledWith('disconnect', expect.any(Function));
    expect(socket.on).toHaveBeenCalledWith('connect_error', expect.any(Function));

    // a second connect with a live socket must not create another one
    socket.connected = true;
    webSocketClient.connect();
    expect(io).toHaveBeenCalledTimes(1);
  });

  test('connect retries the existing socket without creating duplicate listeners', () => {
    const { io } = require('socket.io-client');
    const webSocketClient = require('./webSocketClient').default;

    webSocketClient.connect();
    const first = io.__lastSocket.current;
    first.connected = false; // simulate a dead socket
    webSocketClient.connect();
    expect(io).toHaveBeenCalledTimes(1);
    expect(first.connect).toHaveBeenCalled();
  });

  test('on/emit/off/disconnect delegate to the live socket', () => {
    const { io } = require('socket.io-client');
    const webSocketClient = require('./webSocketClient').default;

    const cb = () => {};
    webSocketClient.on('x', cb); // no socket yet -> no-op, must not throw
    webSocketClient.emit('x', {});
    webSocketClient.off('x');
    webSocketClient.disconnect();

    webSocketClient.connect();
    const socket = io.__lastSocket.current;
    webSocketClient.on('new_data', cb);
    expect(socket.on).toHaveBeenCalledWith('new_data', cb);
    webSocketClient.emit('new_data', { v: 1 });
    expect(socket.emit).toHaveBeenCalledWith('new_data', { v: 1 });
    webSocketClient.off('new_data');
    expect(socket.off).toHaveBeenCalledWith('new_data');
    webSocketClient.disconnect();
    expect(socket.disconnect).toHaveBeenCalled();
  });
});
