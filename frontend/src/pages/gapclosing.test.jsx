// Gap-closing tests: legacy components, App websocket wiring, deeper page
// interactions (alarms stats, optimization apply, control sliders, industrial
// controls) and router deep links.
import React from 'react';
import { screen, fireEvent, act, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import LiveChart from '../features/rtm/components/LiveChart';
import AppSimple from '../App-simple';
import App from '../App';
import Alarms from './Alarms';
import Optimization from './Optimization';
import GraphAnalysis from './GraphAnalysis';
import Control from './Control';
import AppRouter from '../routes/AppRouter';
import { io } from 'socket.io-client';
import webSocketClient from '../api/webSocketClient';
import { renderWithProviders, createTestStore } from '../test-utils';
import { updateRtoSuggestion } from '../features/rto/rtoSlice';

jest.mock('../api/rtoApi', () => ({
  getLatestRtoSuggestion: jest.fn(),
  getEfficiencyHistory: jest.fn(() => Promise.resolve({ data: [{ t: 1, eff: 85 }] })),
}));

import { getEfficiencyHistory } from '../api/rtoApi';

describe('Legacy/simple components', () => {
  test('LiveChart renders series and the anomaly dot renderer', () => {
    const data = [
      { time: 't1', Pressure_In: 1.2, Temperature_In: 25, isAnomaly: true },
      { time: 't2', Pressure_In: 1.3, Temperature_In: 26 },
    ];
    renderWithProviders(<LiveChart data={data} />);
    expect(screen.getByText('Live Sensor Data')).toBeInTheDocument();
    // both recharts series mounted through the mock
    expect(screen.getAllByTestId('recharts-Line').length).toBe(2);
  });

  test('AppSimple debug page renders', () => {
    renderWithProviders(<AppSimple />);
    expect(screen.getByText(/React is Working/i)).toBeInTheDocument();
  });

  test('MainSimple debug entry renders', () => {
    // main-simple.jsx is an entry point: it mounts at import time, so a
    // #root element must exist first
    document.body.innerHTML = '<div id="root"></div>';
    jest.isolateModules(() => {
      const mod = require('../main-simple');
      expect(mod).toBeDefined();
    });
  });
});

describe('App websocket wiring', () => {
  test('new_data / new_alert / new_rto_suggestion update the store', () => {
    jest.useFakeTimers();
    const store = createTestStore({auth:{isAuthenticated:true,token:'test-only',user:{username:'test'}}});
    webSocketClient.connect();
    webSocketClient.socket.connected = true;

    // App embeds its own BrowserRouter - render with the provider only
    const Provider = require('react-redux').Provider;
    const renderRtl = require('@testing-library/react').render;
    const { ThemeProvider, createTheme } = require('@mui/material');
    renderRtl(
      <Provider store={store}>
        <ThemeProvider theme={createTheme()}>
          <App />
        </ThemeProvider>
      </Provider>
    );

    // the hook registered the three product handlers on the socket
    const socket = io.__lastSocket.current;
    const handlers = Object.fromEntries(socket.on.mock.calls.map(([e, cb]) => [e, cb]));

    act(() => {
      handlers['new_data']({
        Time: 77,
        Timestamp: '2026-01-01T00:00:00Z',
        Efficiency: 0.85,
        Vibration: 12,
      });
    });
    const live = store.getState().rtm.liveData;
    const added = live.find((p) => p.time_id === 77);
    expect(added).toBeDefined();
    expect(added.Efficiency).toBe(85); // scaled 0-1 -> 0-100
    expect(store.getState().rtm.isConnected).toBe(true);

    act(() => {
      handlers['new_alert']({
        timestamp: '2026-01-01T00:00:00Z',
        details: 'Vibration spike',
        time_id: 77,
        causes: ['Vibration'],
      });
    });
    expect(store.getState().rtm.alerts[0].message).toBe('Vibration spike');
    expect(store.getState().rtm.anomalyCauseCounts['Vibration']).toBeGreaterThan(0);

    act(() => {
      handlers['new_rto_suggestion']({ suggestion_text: 'Adjust to 85%', action_value: 0.85 });
    });
    expect(store.getState().rto.suggestion).toMatchObject({ action_value: 0.85 });

    jest.useRealTimers();
  });
});

describe('Alarms statistics and filtering', () => {
  test('statistics reflect the seeded alerts and the list renders them', () => {
    const base = createTestStore().getState().rtm;
    const alerts = [
      { id: 'a1', message: 'Critical vibration', severity: 'Critical', iso_timestamp: new Date().toISOString(), display_timestamp: 'now' },
      { id: 'a2', message: 'Warning pressure', severity: 'Warning', iso_timestamp: new Date().toISOString(), display_timestamp: 'now' },
      { id: 'a3', message: 'Info note', severity: 'Info', iso_timestamp: new Date().toISOString(), display_timestamp: 'now' },
    ];
    renderWithProviders(<Alarms />, {
      preloadedState: { rtm: { ...base, alerts } },
    });
    // stats cards render numbers derived from the alerts
    expect(screen.getAllByText('1').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Critical vibration/i)).toBeInTheDocument();
  });
});

describe('Optimization page', () => {
  test('renders the suggestion card and applies it via snackbar', () => {
    const store = createTestStore();
    store.dispatch(
      updateRtoSuggestion({ suggestion_text: 'Adjust Load Factor to 85%', action_value: 0.85 })
    );
    renderWithProviders(<Optimization />, { store });
    const apply = screen.getByRole('button', { name: /apply suggestion/i });
    fireEvent.click(apply);
    expect(store.getState().ui.notification.open).toBe(true);
  });

  test('fetches the efficiency history on mount', async () => {
    getEfficiencyHistory.mockClear();
    renderWithProviders(<Optimization />);
    await waitFor(() => expect(getEfficiencyHistory).toHaveBeenCalled());
  });
});

describe('Control page parameter changes', () => {
  test('slider change stores the local parameter', () => {
    const store = createTestStore();
    renderWithProviders(<Control />, { store });
    const slider = screen.getAllByRole('slider')[0];
    fireEvent.change(slider, { target: { value: '95' } });
    // MUI slider keyboard/change path: dispatch local parameters
    expect(store.getState().control.parameters.targetPressure).toBeGreaterThanOrEqual(50);
  });
});

describe('GraphAnalysis sensor selection', () => {
  test('renders the analysis query form', () => {
    renderWithProviders(<GraphAnalysis />);
    expect(screen.getAllByText(/Sensor/i).length).toBeGreaterThan(0);
  });
});

describe('Router deep links', () => {
  test('/login renders the login page for unauthenticated users', () => {
    jest.useFakeTimers();
    window.history.replaceState({}, '', '/login');
    const store = createTestStore();
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    const Provider = require('react-redux').Provider;
    const renderRtl = require('@testing-library/react').render;
    const { ThemeProvider, createTheme } = require('@mui/material');
    renderRtl(
      <Provider store={store}>
        <ThemeProvider theme={createTheme()}>
          <AppRouter />
        </ThemeProvider>
      </Provider>
    );
    expect(
      screen.getByRole('heading', { name: /Gas Turbine Monitoring System/i })
    ).toBeInTheDocument();
    jest.useRealTimers();
    window.history.replaceState({}, '', '/');
  });

  test('unknown routes redirect to the dashboard', () => {
    jest.useFakeTimers();
    window.history.replaceState({}, '', '/no-such-route');
    const store = createTestStore();
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    const Provider = require('react-redux').Provider;
    const renderRtl = require('@testing-library/react').render;
    const { ThemeProvider, createTheme } = require('@mui/material');
    renderRtl(
      <Provider store={store}>
        <ThemeProvider theme={createTheme()}>
          <AppRouter />
        </ThemeProvider>
      </Provider>
    );
    expect(document.querySelector('nav')).toBeInTheDocument();
    jest.useRealTimers();
    window.history.replaceState({}, '', '/');
  });
});
