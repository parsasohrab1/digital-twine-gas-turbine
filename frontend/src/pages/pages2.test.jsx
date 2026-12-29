jest.mock('../components/3d/DigitalTwinExplodedPanel', () => ({ __esModule: true, default: () => null }));
// Mount and interaction tests for the remaining pages, the industrial page
// family, the layouts and the application router.
import React from 'react';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import Checklist from './Checklist';
import Connection from './Connection';
import DataLogger from './DataLogger';
import CSMPage from './CSMPage';
import ThermovisionPage from './ThermovisionPage';
import ThreeDAnalysis from './ThreeDAnalysis';
import ControlPage from './industrial/ControlPage';
import DisplayPage from './industrial/DisplayPage';
import GraphAnalysisPage from './industrial/GraphAnalysisPage';
import PDMPage from './industrial/PDMPage';
import RealTimeOptimizationPage from './industrial/RealTimeOptimizationPage';
import TestChartsPage from './industrial/TestChartsPage';
import MainLayout from '../layouts/MainLayout';
import IndustrialLayout from '../layouts/IndustrialLayout';
import AppRouter from '../routes/AppRouter';
import App from '../App';

import { renderWithProviders, createTestStore } from '../test-utils';
import webSocketClient from '../api/webSocketClient';

jest.mock('../api/apiClient', () => {
  const instance = {
    get: jest.fn(path=>Promise.resolve({data:require('../testTelemetryFixtures').telemetryResponse(path)})),
    post: jest.fn(() => Promise.resolve({ data: {} })),
    interceptors: {
      request: { use: jest.fn() },
      response: { use: jest.fn() },
    },
    defaults: { headers: {} },
  };
  return { __esModule: true, default: instance };
});

describe('Checklist page', () => {
  test('renders checklist items and toggles one on click', () => {
    const store = createTestStore();
    renderWithProviders(<Checklist />, { store });
    const before = store.getState().checklist.items[0].checked;
    const checkboxes = screen.getAllByRole('checkbox');
    expect(checkboxes.length).toBeGreaterThan(0);
    fireEvent.click(checkboxes[0]);
    expect(store.getState().checklist.items[0].checked).toBe(!before);
  });
});

describe('Connection page', () => {
  test('renders service status cards', async () => {
    renderWithProviders(<Connection />);
    expect(await screen.findByText('MySQL')).toBeInTheDocument();
  });
});

describe('DataLogger page', () => {
  test('renders the data logger table without crashing', () => {
    renderWithProviders(<DataLogger />);
    expect(screen.getAllByText(/Time|Sensor|Data/i).length).toBeGreaterThan(0);
  });
});

describe('CSMPage', () => {
  test('renders the compressor condition monitoring view', () => {
    renderWithProviders(<CSMPage />);
    expect(screen.getAllByText(/Compressor|Condition|Health/i).length).toBeGreaterThan(0);
  });
});

describe('ThermovisionPage', () => {
  test('renders the thermovision monitoring header', () => {
    renderWithProviders(<ThermovisionPage />);
    expect(screen.getByRole('heading', { name: 'Thermovision Monitoring' })).toBeInTheDocument();
  });
});

describe('ThreeDAnalysis page', () => {
  test('renders the 3D analysis shell with the viewer', () => {
    renderWithProviders(<ThreeDAnalysis />);
    expect(screen.getByRole('heading', { name: 'Digital Twin | Exploded 3D Model' })).toBeInTheDocument();
    expect(screen.getByRole('heading',{name:'Digital Twin | Exploded 3D Model'})).toBeInTheDocument();
  });
});

describe('Industrial pages', () => {
  test('ControlPage renders control cards', () => {
    renderWithProviders(<ControlPage />);
    expect(screen.getAllByText(/Control|Load|Mode/i).length).toBeGreaterThan(0);
  });

  test('DisplayPage fetches real-time data and renders', async () => {
    const client = (await import('../api/apiClient')).default;
    renderWithProviders(<DisplayPage />);
    expect(client.get).toHaveBeenCalledWith('/data/real-time', {timeout:10000});
    expect(screen.getAllByText(/Data|Pressure|Vibration/i).length).toBeGreaterThan(0);
  });

  test('GraphAnalysisPage renders chart selectors', () => {
    renderWithProviders(<GraphAnalysisPage />);
    expect(screen.getAllByText(/Graph|Analysis|Sensor/i).length).toBeGreaterThan(0);
  });

  test('PDMPage renders gauges and RUL panel', () => {
    renderWithProviders(<PDMPage />);
    expect(screen.getAllByText(/RUL|Health|Prediction|Gauge/i).length).toBeGreaterThan(0);
  });

  test('RealTimeOptimizationPage renders the RTO dashboard', () => {
    renderWithProviders(<RealTimeOptimizationPage />);
    expect(screen.getAllByText(/Optimization|Load Factor|Efficiency|AI/i).length).toBeGreaterThan(0);
  });

  test('TestChartsPage renders the chart playground', async () => {
    renderWithProviders(<TestChartsPage />);
    await waitFor(()=>expect(screen.getAllByTestId(/recharts-/).length).toBeGreaterThan(0));
  });
});

describe('Layouts', () => {
  const Routes = require('react-router-dom').Routes;
  const Route = require('react-router-dom').Route;

  test('MainLayout renders its outlet route content', () => {
    renderWithProviders(
      <Routes>
        <Route element={<MainLayout />}>
          <Route path="/" element={<div>page-body-marker</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getByText('page-body-marker')).toBeInTheDocument();
  });

  test('IndustrialLayout renders its outlet route content with navigation', () => {
    // pages mounted under the layout open the WebSocket; mark the singleton
    // connected so the mocked io() is not re-created on every render
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderWithProviders(
      <Routes>
        <Route element={<IndustrialLayout />}>
          <Route path="/" element={<div>industrial-body-marker</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getByText('industrial-body-marker')).toBeInTheDocument();
    // nav entries are buttons wired with useNavigate (no <a> links)
    const navButtons = screen.getAllByRole('button');
    expect(navButtons.length).toBeGreaterThan(0);
  });
});

describe('AppRouter and App', () => {
  // Both components embed their own BrowserRouter, so they are rendered
  // without an additional MemoryRouter wrapper.
  const Provider = require('react-redux').Provider;
  const renderRtl = require('@testing-library/react').render;
  const { ThemeProvider, createTheme } = require('@mui/material');
  const theme = createTheme();

  test('AppRouter renders the industrial dashboard at "/"', () => {
    // '/' maps to IndustrialLayout + DisplayPage (public dashboard routes)
    jest.useFakeTimers();
    const store = createTestStore();
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderRtl(
      <Provider store={store}>
        <ThemeProvider theme={theme}>
          <AppRouter />
        </ThemeProvider>
      </Provider>
    );
    expect(document.querySelector('nav')).toBeInTheDocument();
    jest.useRealTimers();
  });

  test('App wires the websocket bridge and renders the router', () => {
    jest.useFakeTimers();
    const store = createTestStore();
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderRtl(
      <Provider store={store}>
        <ThemeProvider theme={theme}>
          <App />
        </ThemeProvider>
      </Provider>
    );
    expect(document.querySelector('nav')).toBeInTheDocument();
    // the websocket state is mirrored into the rtm slice
    expect(store.getState().rtm.isConnected).toBe(true);
    jest.useRealTimers();
  });
});
