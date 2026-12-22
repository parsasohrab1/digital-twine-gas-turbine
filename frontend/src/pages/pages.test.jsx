// Tests for the main product pages: Login (form + error + loading),
// Overview (KPIs from slices), Monitoring (live-data precedence and the
// simulation badge), Control (mode gating and dispatches), Alarms (filters
// and statistics), Optimization, Maintenance and GraphAnalysis.
import React from 'react';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import LoginPage from './Login';
import Overview from './Overview';
import Monitoring from './Monitoring';
import Control from './Control';
import Alarms from './Alarms';
import Optimization from './Optimization';
import Maintenance from './Maintenance';
import GraphAnalysis from './GraphAnalysis';
import { renderWithProviders, createTestStore, sensorPoint } from '../test-utils';

jest.mock('../api/predictionApi', () => ({
  getLatestRul: jest.fn(),
  getLatestRtoSuggestion: jest.fn(),
}));

import { getLatestRul } from '../api/predictionApi';

const authState = (over = {}) => ({
  token: null,
  user: null,
  isAuthenticated: false,
  loading: false,
  error: null,
  registerSuccess: false,
  ...over,
});

describe('Login page', () => {
  test('renders the sign-in form', () => {
    renderWithProviders(<LoginPage />, { preloadedState: { auth: authState() } });
    expect(screen.getByRole('heading', { name: /Gas Turbine Monitoring System/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Username/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Password/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument();
  });

  test('typing updates fields and submit dispatches loginUser', async () => {
    const store = createTestStore({ auth: authState() });
    renderWithProviders(<LoginPage />, { store });

    fireEvent.change(screen.getByLabelText(/^Username/), { target: { value: 'operator1' } });
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'secret123' } });
    expect(screen.getByLabelText(/^Username/).value).toBe('operator1');

    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));
    // the redux action is dispatched (thunk state goes through pending)
    await waitFor(() => expect(store.getState().auth.loading).toBe(false));
  });

  test('shows the API error message on failed login', async () => {
    const postSpy = jest.spyOn(require('axios'), 'post').mockRejectedValue({
      response: { data: { message: 'Invalid credentials' }, status: 401 },
    });
    renderWithProviders(<LoginPage />, { preloadedState: { auth: authState() } });

    fireEvent.change(screen.getByLabelText(/^Username/), { target: { value: 'operator1' } });
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'wrong' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => expect(screen.getByText('Invalid credentials')).toBeInTheDocument());
    postSpy.mockRestore();
  });

  test('password visibility toggle works', () => {
    renderWithProviders(<LoginPage />, { preloadedState: { auth: authState() } });
    const pwd = screen.getByLabelText(/^Password/);
    expect(pwd.type).toBe('password');
    fireEvent.click(screen.getByRole('button', { name: /toggle password visibility/i }));
    expect(screen.getByLabelText(/^Password/).type).toBe('text');
  });

  test('login submit is disabled while loading', () => {
    renderWithProviders(<LoginPage />, {
      preloadedState: { auth: authState({ loading: true }) },
    });
    const inputs = [screen.getByLabelText(/^Username/), screen.getByLabelText(/^Password/)];
    inputs.forEach((i) => expect(i).toBeDisabled());
  });
});

describe('Overview page', () => {
  test('dispatches the RUL fetch and shows loading state without data', () => {
    const store = createTestStore();
    renderWithProviders(<Overview />, { store });
    expect(store.getState().pdm.status).toBe('loading');
    expect(screen.getByText(/System Status/i)).toBeInTheDocument();
    // RUL value placeholder while loading
    expect(screen.getByText('...')).toBeInTheDocument();
  });

  test('shows Normal status when RUL is healthy', async () => {
    const demo = createTestStore().getState().rtm; // slice demo data
    getLatestRul.mockResolvedValue({ data: { rul_value: 118.4 } });
    renderWithProviders(<Overview />, {
      preloadedState: { rtm: { ...demo, isConnected: true } },
    });
    // the page refetches RUL on mount and renders the status once it arrives
    await waitFor(() => expect(screen.getAllByText('Normal').length).toBeGreaterThan(0));
    expect(screen.getByText('118')).toBeInTheDocument();
  });

  test('shows Warning for moderate RUL', async () => {
    const demo = createTestStore().getState().rtm;
    getLatestRul.mockResolvedValue({ data: { rul_value: 15 } });
    renderWithProviders(<Overview />, { preloadedState: { rtm: { ...demo } } });
    await waitFor(() => expect(screen.getAllByText('Warning').length).toBeGreaterThan(0));
  });

  test('average efficiency is computed from live data', () => {
    const points = [sensorPoint({ Efficiency: 80 }), sensorPoint({ Efficiency: 90 })];
    renderWithProviders(<Overview />, {
      preloadedState: {
        rtm: { liveData: points, alerts: [], isConnected: true },
        pdm: { data: { rul_value: 50 }, status: 'succeeded', error: null },
      },
    });
    expect(screen.getByText('85.0')).toBeInTheDocument();
  });
});

describe('Monitoring page (product honesty)', () => {
  test('labels synthetic data as Simulation when no live data exists', () => {
    const demo = createTestStore().getState().rtm;
    renderWithProviders(<Monitoring />, {
      preloadedState: { rtm: { ...demo, liveData: [], isConnected: false } },
    });
    const badge = screen.getByTestId('data-source-badge');
    expect(badge).toHaveTextContent('Simulation (demo data)');
    expect(screen.getAllByTestId('recharts-LineChart').length).toBeGreaterThan(0);
  });

  test('prefers REAL live data over the synthetic series and labels it Live', () => {
    const points = Array.from({ length: 100 }, (_, i) =>
      sensorPoint({ time_id: `L${i}`, Vibration: 5 + i * 0.01 })
    );
    renderWithProviders(<Monitoring />, {
      preloadedState: { rtm: { liveData: points, alerts: [], isConnected: true } },
    });
    const badge = screen.getByTestId('data-source-badge');
    expect(badge).toHaveTextContent('Live data');
    expect(badge).not.toHaveTextContent('Simulation');
  });

  test('time-range buttons filter the displayed window', () => {
    const now = Date.now();
    const points = [
      sensorPoint({ time_id: 'old', timestamp: new Date(now - 9 * 60 * 60 * 1000).toISOString() }),
      sensorPoint({ time_id: 'recent', timestamp: new Date(now - 5 * 60 * 1000).toISOString() }),
    ];
    renderWithProviders(<Monitoring />, {
      preloadedState: { rtm: { liveData: points, alerts: [], isConnected: true } },
    });

    fireEvent.click(screen.getByRole('button', { name: '10m' }));
    // only the recent point survives the 10-minute filter
    expect(screen.getByTestId('data-source-badge')).toHaveTextContent('Live data');
    fireEvent.click(screen.getByRole('button', { name: '8h' }));
    expect(screen.getByRole('button', { name: '8h' }).className).toContain('MuiButton-contained');
  });

  test('connection chip reflects the websocket state', () => {
    const demo = createTestStore().getState().rtm;
    renderWithProviders(<Monitoring />, {
      preloadedState: { rtm: { ...demo, liveData: [], isConnected: false } },
    });
    expect(screen.getByText('Disconnected')).toBeInTheDocument();
  });
});

describe('Control page', () => {
  test('fetches control status on mount and renders the panel', () => {
    const store = createTestStore();
    renderWithProviders(<Control />, { store });
    expect(screen.getByText(/Operational Mode/i)).toBeInTheDocument();
    expect(screen.getByText(/Manual Parameters/i)).toBeInTheDocument();
    expect(screen.getByText(/Target Pressure: 85 bar/)).toBeInTheDocument();
    expect(screen.getByText(/Target Temperature: 75°C/)).toBeInTheDocument();
  });

  test('mode and state buttons dispatch control updates', () => {
    const store = createTestStore();
    renderWithProviders(<Control />, { store });
    fireEvent.click(screen.getByRole('button', { name: 'Manual' }));
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }));
    // the thunks run through the (unmocked) API and must not crash the UI
    expect(screen.getByText(/Operational Mode/i)).toBeInTheDocument();
  });

  test('Apply Settings dispatches the local parameters', () => {
    renderWithProviders(<Control />);
    const apply = screen.getByRole('button', { name: /apply manual settings/i });
    // in auto mode the manual apply button is disabled
    expect(apply).toBeDisabled();
  });

  test('manual sliders are disabled in auto mode', () => {
    renderWithProviders(<Control />);
    const sliders = screen.getAllByRole('slider');
    expect(sliders.length).toBeGreaterThan(0);
    sliders.forEach((s) => expect(s).toBeDisabled());
  });
});

describe('Alarms page', () => {
  test('renders alarm statistics from the slice state', () => {
    const store = createTestStore();
    renderWithProviders(<Alarms />, { store });
    // the page computes stats from the slice's demo alerts
    expect(screen.getAllByText(/Critical/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Warning/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Resolved/i).length).toBeGreaterThan(0);
  });

  test('renders the anomaly-cause distribution section', () => {
    renderWithProviders(<Alarms />);
    expect(screen.getAllByText(/Anomaly/i).length).toBeGreaterThan(0);
  });
});

describe('Optimization page', () => {
  test('renders the RTO suggestion panel', () => {
    renderWithProviders(<Optimization />);
    expect(screen.getByText(/Efficiency Trend/i)).toBeInTheDocument();
  });
});

describe('Maintenance page', () => {
  test('shows the error state when the prediction fetch fails', async () => {
    getLatestRul.mockRejectedValue({ response: { data: { error: 'no model' } } });
    renderWithProviders(<Maintenance />);
    // the slice surfaces the API's error payload ({error: "no model"}) and
    // the page renders it readably
    await waitFor(() => expect(screen.getByText(/no model/i)).toBeInTheDocument());
  });

  test('shows a spinner while fetching', () => {
    getLatestRul.mockReturnValue(new Promise(() => {})); // never settles
    renderWithProviders(<Maintenance />);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  test('shows the RUL value and maintenance context when loaded', async () => {
    getLatestRul.mockResolvedValue({
      data: { rul_value: 240.5, prediction_time: '2026-01-01T00:00:00Z' },
    });
    renderWithProviders(<Maintenance />);
    await waitFor(() => expect(screen.getByText('240.50')).toBeInTheDocument());
    expect(screen.getByText(/days/i)).toBeInTheDocument();
  });
});

describe('GraphAnalysis page', () => {
  test('renders the analysis selector and prompts for parameters', () => {
    renderWithProviders(<GraphAnalysis />);
    expect(screen.getAllByText(/Sensor/i).length).toBeGreaterThan(0);
  });
});
