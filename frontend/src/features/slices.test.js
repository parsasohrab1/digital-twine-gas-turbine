// Tests for all Redux slices: async thunk lifecycles (API success/error),
// reducer transitions, and the RTM live-data windowing logic.
import { configureStore } from '@reduxjs/toolkit';
import authReducer, {
  loginUser,
  registerUser,
  logoutUser,
} from './auth/authSlice';
import rtmReducer, {
  fetchHistoricalData,
  addDataPoint,
  addAlert,
  markAsAnomaly,
  clearHistoricalData,
  clearLiveData,
  setConnectionStatus,
} from './rtm/rtmSlice';
import pdmReducer, { fetchLatestRul } from './pdm/pdmSlice';
import rtoReducer, {
  fetchEfficiencyHistory,
  updateRtoSuggestion,
} from './rto/rtoSlice';
import controlReducer, {
  fetchControlStatus,
  postControlUpdate,
  setLocalParameters,
} from './control/controlSlice';
import analysisReducer, { fetchAnalysisData } from './analysis/analysisSlice';
import uiReducer, { showSnackbar, hideSnackbar } from './ui/uiSlice';
import threeDReducer, { setViewMode, setComponentFocus } from './threeD/threeDSlice';
import checklistReducer, { toggleChecklistItem } from './checklist/checklistSlice';

jest.mock('./auth/authSlice', () => {
  const actual = jest.requireActual('./auth/authSlice');
  return actual;
});

jest.mock('./rtm/rtmSlice', () => {
  const actual = jest.requireActual('./rtm/rtmSlice');
  return actual;
});

jest.mock('./pdm/pdmSlice', () => {
  const actual = jest.requireActual('./pdm/pdmSlice');
  return actual;
});

jest.mock('./rto/rtoSlice', () => {
  const actual = jest.requireActual('./rto/rtoSlice');
  return actual;
});

jest.mock('./control/controlSlice', () => {
  const actual = jest.requireActual('./control/controlSlice');
  return actual;
});

jest.mock('./analysis/analysisSlice', () => {
  const actual = jest.requireActual('./analysis/analysisSlice');
  return actual;
});

// API mocks used by the thunks
jest.mock('../api/controlApi', () => ({
  getControlStatus: jest.fn(),
  updateControlSettings: jest.fn(),
}));
jest.mock('../api/rtmApi', () => ({
  getSystemStatus: jest.fn(),
  getHistoricalData: jest.fn(),
}));
jest.mock('../api/predictionApi', () => ({
  getLatestRul: jest.fn(),
  getLatestRtoSuggestion: jest.fn(),
}));
jest.mock('../api/rtoApi', () => ({
  getLatestRtoSuggestion: jest.fn(),
  getEfficiencyHistory: jest.fn(),
}));
jest.mock('../api/analysisApi', () => ({
  getAnalysisData: jest.fn(),
}));

import {
  getControlStatus,
  updateControlSettings,
} from '../api/controlApi';
import { getHistoricalData } from '../api/rtmApi';
import { getLatestRul } from '../api/predictionApi';
import { getEfficiencyHistory } from '../api/rtoApi';
import { getAnalysisData } from '../api/analysisApi';

const buildStore = () =>
  configureStore({
    reducer: {
      auth: authReducer,
      rtm: rtmReducer,
      pdm: pdmReducer,
      rto: rtoReducer,
      control: controlReducer,
      analysis: analysisReducer,
      ui: uiReducer,
      threeD: threeDReducer,
      checklist: checklistReducer,
    },
    middleware: (g) => g({ serializableCheck: false, immutableCheck: false }),
  });

describe('authSlice', () => {
  beforeEach(() => {
    localStorage.clear();
    jest.clearAllMocks();
  });

  test('loginUser success stores token and user', async () => {
    const store = buildStore();
    axiosPostMock({
      token: 'jwt-1',
      user: { id: 1, username: 'op', role: 'admin' },
    });
    await store.dispatch(loginUser({ username: 'op', password: 'x' }));
    const s = store.getState().auth;
    expect(s.loading).toBe(false);
    expect(s.isAuthenticated).toBe(true);
    expect(s.token).toBe('jwt-1');
    expect(localStorage.getItem('token')).toBe('jwt-1');
    expect(JSON.parse(localStorage.getItem('user'))).toMatchObject({ username: 'op' });
  });

  test('loginUser failure surfaces the API message', async () => {
    const store = buildStore();
    axiosPostMockError({ message: 'Invalid credentials' }, 401);
    await store.dispatch(loginUser({ username: 'op', password: 'x' }));
    const s = store.getState().auth;
    expect(s.loading).toBe(false);
    expect(s.isAuthenticated).toBe(false);
    expect(s.error).toBe('Invalid credentials');
    expect(localStorage.getItem('token')).toBeNull();
  });

  test('registerUser success and failure', async () => {
    const store = buildStore();
    axiosPostMock({ message: 'created' });
    await store.dispatch(registerUser({ username: 'n1', email: 'a@b.c', password: 'x' }));
    expect(store.getState().auth.registerSuccess).toBe(true);

    axiosPostMockError({ message: 'Username taken' }, 400);
    await store.dispatch(registerUser({ username: 'n1', email: 'a@b.c', password: 'x' }));
    expect(store.getState().auth.error).toBe('Username taken');
  });

  test('logoutUser clears localStorage even when the API call fails', async () => {
    localStorage.setItem('token', 't');
    localStorage.setItem('user', '{"id":1}');
    const store = buildStore();
    axiosPostMockError({ message: 'no server' }, 500);
    await store.dispatch(logoutUser());
    expect(localStorage.getItem('token')).toBeNull();
    expect(localStorage.getItem('user')).toBeNull();
    expect(store.getState().auth.isAuthenticated).toBe(false);
  });

  test('logoutUser without a token only clears local state', async () => {
    localStorage.setItem('token', 't');
    const store = buildStore();
    await store.dispatch(logoutUser());
    expect(localStorage.getItem('token')).toBeNull();
  });

  test('auth state restores user from localStorage at module load', () => {
    // initialState is computed once at module import (app startup), so the
    // restore behavior is verified with a fresh module registry.
    jest.resetModules();
    localStorage.setItem('token', 'jwt-x');
    localStorage.setItem('user', JSON.stringify({ id: 3, username: 'restored' }));
    const freshReducer = require('./auth/authSlice').default;
    const state = freshReducer(undefined, { type: '@@INIT' });
    expect(state.token).toBe('jwt-x');
    expect(state.user).toMatchObject({ username: 'restored' });
    expect(state.isAuthenticated).toBe(true);
  });
});

describe('controlSlice', () => {
  beforeEach(() => jest.clearAllMocks());

  test('fetchControlStatus merges payload', async () => {
    getControlStatus.mockResolvedValue({
      data: { controlMode: 'manual', systemState: 'paused' },
    });
    const store = buildStore();
    await store.dispatch(fetchControlStatus());
    const s = store.getState().control;
    expect(s.controlMode).toBe('manual');
    expect(s.systemState).toBe('paused');
    expect(s.status).toBe('succeeded');
  });

  test('postControlUpdate replaces state with the new state payload', async () => {
    updateControlSettings.mockResolvedValue({
      data: { newState: { controlMode: 'manual', parameters: { targetPressure: 90 } } },
    });
    const store = buildStore();
    await store.dispatch(postControlUpdate({ controlMode: 'manual' }));
    expect(store.getState().control.controlMode).toBe('manual');
    expect(store.getState().control.parameters.targetPressure).toBe(90);
  });

  test('setLocalParameters merges locally', () => {
    const store = buildStore();
    store.dispatch(setLocalParameters({ targetTemperature: 80 }));
    expect(store.getState().control.parameters).toMatchObject({
      targetPressure: 85,
      targetTemperature: 80,
    });
  });

  test('failed API calls leave the previous state intact', async () => {
    getControlStatus.mockRejectedValue(new Error('down'));
    const store = buildStore();
    await store.dispatch(fetchControlStatus());
    expect(store.getState().control.controlMode).toBe('auto');
  });
});

describe('pdmSlice', () => {
  beforeEach(() => jest.clearAllMocks());

  test('fetchLatestRul success stores data', async () => {
    getLatestRul.mockResolvedValue({ data: { rul_days: 421.5 } });
    const store = buildStore();
    await store.dispatch(fetchLatestRul());
    const s = store.getState().pdm;
    expect(s.status).toBe('succeeded');
    expect(s.data).toEqual({ rul_days: 421.5 });
  });

  test('fetchLatestRul failure stores the API error', async () => {
    getLatestRul.mockRejectedValue({ response: { data: { error: 'no model' } } });
    const store = buildStore();
    await store.dispatch(fetchLatestRul());
    const s = store.getState().pdm;
    expect(s.status).toBe('failed');
    expect(s.error).toBe('no model');
  });
});

describe('rtoSlice', () => {
  beforeEach(() => jest.clearAllMocks());

  test('fetchEfficiencyHistory lifecycle', async () => {
    getEfficiencyHistory.mockResolvedValue({ data: [{ t: 1, eff: 85 }] });
    const store = buildStore();
    await store.dispatch(fetchEfficiencyHistory());
    expect(store.getState().rto.historyStatus).toBe('succeeded');
    expect(store.getState().rto.history).toEqual([{ t: 1, eff: 85 }]);

    getEfficiencyHistory.mockRejectedValue({ response: { data: { e: 1 } } });
    await store.dispatch(fetchEfficiencyHistory());
    expect(store.getState().rto.historyStatus).toBe('failed');
  });

  test('updateRtoSuggestion stores the websocket suggestion', () => {
    const store = buildStore();
    store.dispatch(
      updateRtoSuggestion({ suggestion_text: 'Adjust to 85%', action_value: 0.85 })
    );
    const s = store.getState().rto;
    expect(s.suggestion).toMatchObject({ action_value: 0.85 });
    expect(s.status).toBe('succeeded');
  });
});

describe('analysisSlice', () => {
  beforeEach(() => jest.clearAllMocks());

  test('stores data in the bucket matching the analysis type', async () => {
    const store = buildStore();
    getAnalysisData.mockResolvedValue({ data: [{ x: 1 }] });
    await store.dispatch(fetchAnalysisData({ analysis_type: 'trend', sensor1: 'Vibration' }));
    expect(store.getState().analysis.trendData).toEqual([{ x: 1 }]);
    expect(store.getState().analysis.status).toBe('succeeded');

    getAnalysisData.mockResolvedValue({ data: { correlation_coefficient: 0.9 } });
    await store.dispatch(
      fetchAnalysisData({ analysis_type: 'correlation', sensor1: 'A', sensor2: 'B' })
    );
    expect(store.getState().analysis.correlationData).toEqual({ correlation_coefficient: 0.9 });

    getAnalysisData.mockResolvedValue({ data: [{ range: '1-2' }] });
    await store.dispatch(fetchAnalysisData({ analysis_type: 'distribution', sensor1: 'A' }));
    expect(store.getState().analysis.distributionData).toEqual([{ range: '1-2' }]);
  });

  test('rejection records the error', async () => {
    const store = buildStore();
    getAnalysisData.mockRejectedValue({ response: { data: { error: 'bad sensor' } } });
    await store.dispatch(fetchAnalysisData({ analysis_type: 'trend', sensor1: 'X' }));
    const s = store.getState().analysis;
    expect(s.status).toBe('failed');
    expect(s.error).toEqual({ error: 'bad sensor' });
  });
});

describe('rtmSlice reducers', () => {
  // The slice's own initial state ships a 100-point simulated demo series;
  // the reducer logic under test is exercised from an empty base.
  const emptyBase = () => {
    const s = { ...rtmReducer(undefined, { type: '@@INIT' }) };
    s.liveData = [];
    s.alerts = [];
    s.unmatchedAnomalies = {};
    s.anomalyCauseCounts = {};
    s.maxDataPoints = 500;
    return s;
  };

  test('setConnectionStatus toggles the flag', () => {
    const state = rtmReducer(undefined, setConnectionStatus(true));
    expect(state.isConnected).toBe(true);
  });

  test('addDataPoint appends and trims to maxDataPoints', () => {
    let state = emptyBase();
    const max = state.maxDataPoints;
    for (let i = 0; i < max + 5; i++) {
      state = rtmReducer(state, addDataPoint({ time_id: `X${i}` }));
    }
    expect(state.liveData.length).toBe(max);
    expect(state.liveData[0].time_id).toBe('X5'); // oldest trimmed
    expect(state.liveData.at(-1).time_id).toBe(`X${max + 4}`);
  });

  test('addDataPoint ignores duplicate time_ids', () => {
    let state = emptyBase();
    state = rtmReducer(state, addDataPoint({ time_id: 'T1' }));
    state = rtmReducer(state, addDataPoint({ time_id: 'T1' }));
    expect(state.liveData.length).toBe(1);
  });

  test('addDataPoint attaches an earlier-arrived anomaly', () => {
    let state = emptyBase();
    state = rtmReducer(state, markAsAnomaly({ time_id: 'T9', causes: ['Vibration'] }));
    expect(state.unmatchedAnomalies['T9']).toEqual(['Vibration']);
    state = rtmReducer(state, addDataPoint({ time_id: 'T9' }));
    expect(state.liveData[0].anomalyCauses).toEqual(['Vibration']);
    expect(state.unmatchedAnomalies['T9']).toBeUndefined();
  });

  test('markAsAnomaly updates an existing point and counts causes', () => {
    let state = emptyBase();
    state = rtmReducer(state, addDataPoint({ time_id: 'T1' }));
    state = rtmReducer(state, markAsAnomaly({ time_id: 'T1', causes: ['Vibration', 'Power'] }));
    expect(state.liveData[0].anomalyCauses).toEqual(['Vibration', 'Power']);
    expect(state.anomalyCauseCounts['Vibration']).toBe(1);
    state = rtmReducer(state, markAsAnomaly({ time_id: 'T1', causes: ['Vibration'] }));
    expect(state.anomalyCauseCounts['Vibration']).toBe(2);
    // unknown cause key gets created
    state = rtmReducer(state, markAsAnomaly({ time_id: 'T1', causes: ['NewCause'] }));
    expect(state.anomalyCauseCounts['NewCause']).toBe(1);
  });

  test('addAlert deduplicates consecutive identical messages', () => {
    let state = emptyBase();
    state = rtmReducer(state, addAlert({ message: 'High vibration', time_id: 'T1' }));
    state = rtmReducer(state, addAlert({ message: 'High vibration', time_id: 'T1' }));
    expect(state.alerts.length).toBe(1);
    state = rtmReducer(state, addAlert({ message: 'Other alert', time_id: 'T2' }));
    expect(state.alerts.length).toBe(2);
  });

  test('clearLiveData keeps at most 75 newest points', () => {
    let state = emptyBase();
    for (let i = 0; i < 100; i++) {
      state = rtmReducer(state, addDataPoint({ time_id: `T${i}` }));
    }
    expect(state.liveData.length).toBe(100);
    state = rtmReducer(state, clearLiveData());
    expect(state.liveData.length).toBe(75);
    expect(state.liveData[0].time_id).toBe('T25');
  });

  test('clearHistoricalData resets history and status', async () => {
    getHistoricalData.mockResolvedValue({ data: [] });
    const store = buildStore();
    await store.dispatch(fetchHistoricalData('-1h'));
    expect(store.getState().rtm.historicalData).toEqual([]);
    store.dispatch(clearHistoricalData());
    expect(store.getState().rtm.status).toBe('idle');
  });

  test('fetchHistoricalData pivots flat field records into chart rows', async () => {
    getHistoricalData.mockResolvedValue({
      data: [
        { time: 't1', time_id: 1, field: 'Vibration', value: 0.9 },
        { time: 't1', time_id: 1, field: 'Power_Consumption', value: 5500 },
        { time: 't2', time_id: 2, field: 'Vibration', value: 1.1 },
      ],
    });
    const store = buildStore();
    await store.dispatch(fetchHistoricalData('-10m'));
    const rows = store.getState().rtm.historicalData;
    // pivot keys rows by time; time_id mirrors the time string (slice behavior)
    expect(rows).toEqual([
      { time: 't1', time_id: 't1', Vibration: 0.9, Power_Consumption: 5500 },
      { time: 't2', time_id: 't2', Vibration: 1.1 },
    ]);
    expect(store.getState().rtm.status).toBe('succeeded');
  });

  test('fetchHistoricalData failure sets failed status', async () => {
    getHistoricalData.mockRejectedValue({ response: { data: 'backend down' } });
    const store = buildStore();
    await store.dispatch(fetchHistoricalData('-10m'));
    expect(store.getState().rtm.status).toBe('failed');
  });

  test('initial state ships a bounded simulated live series for the demo', () => {
    const state = rtmReducer(undefined, { type: '@@INIT' });
    expect(Array.isArray(state.liveData)).toBe(true);
    expect(state.liveData.length).toBeGreaterThan(0);
    expect(state.isConnected).toBe(false);
  });
});

describe('uiSlice / threeDSlice / checklistSlice', () => {
  test('showSnackbar and hideSnackbar control the notification', () => {
    const store = buildStore();
    store.dispatch(showSnackbar({ message: 'Saved', severity: 'success' }));
    expect(store.getState().ui.notification).toMatchObject({
      open: true,
      message: 'Saved',
      severity: 'success',
    });
    store.dispatch(showSnackbar({ message: 'Default severity' }));
    expect(store.getState().ui.notification.severity).toBe('info');
    store.dispatch(hideSnackbar());
    expect(store.getState().ui.notification.open).toBe(false);
  });

  test('threeD view mode and component focus', () => {
    const store = buildStore();
    store.dispatch(setViewMode('exploded'));
    store.dispatch(setComponentFocus('turbine1'));
    expect(store.getState().threeD).toMatchObject({
      viewMode: 'exploded',
      componentFocus: 'turbine1',
    });
  });

  test('toggleChecklistItem flips the checked flag', () => {
    const state = checklistReducer(undefined, { type: '@@INIT' });
    const firstId = state.items[0].id;
    const before = state.items[0].checked;
    const after = checklistReducer(state, toggleChecklistItem(firstId));
    expect(after.items[0].checked).toBe(!before);
    // unknown id is a safe no-op
    const untouched = checklistReducer(after, toggleChecklistItem('no-such-id'));
    expect(untouched.items[0].checked).toBe(!before);
  });
});

// --- helpers ---------------------------------------------------------------

function axiosPostMock(payload) {
  jest.spyOn(require('axios'), 'post').mockResolvedValue({ data: payload });
}

function axiosPostMockError(payload, status) {
  jest
    .spyOn(require('axios'), 'post')
    .mockRejectedValue({ response: { data: payload, status } });
}
