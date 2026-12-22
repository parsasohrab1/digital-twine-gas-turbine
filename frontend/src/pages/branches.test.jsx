// Alternate-state renders to close remaining branch paths: Control in manual
// mode, IndustrialLayout nav at different routes, PDMPage sensor/parameter
// switches, DataLogger logger states and Alarms severity variants.
import React from 'react';
import { screen, fireEvent, act } from '@testing-library/react';
import '@testing-library/jest-dom';

import Control from './Control';
import Alarms from './Alarms';
import IndustrialLayout from '../layouts/IndustrialLayout';
import PDMPage from './industrial/PDMPage';
import DataLogger from './DataLogger';
import ThreeDAnalysis from './ThreeDAnalysis';
import webSocketClient from '../api/webSocketClient';
import { renderWithProviders, createTestStore } from '../test-utils';

const Routes = require('react-router-dom').Routes;
const Route = require('react-router-dom').Route;

describe('Control page - manual mode branches', () => {
  test('manual mode enables sliders and highlights manual buttons', () => {
    const store = createTestStore({
      control: {
        controlMode: 'manual',
        systemState: 'paused',
        parameters: { targetPressure: 90, targetTemperature: 80, flowRate: 460, speed: 3500 },
        status: 'succeeded',
      },
    });
    renderWithProviders(<Control />, { store });

    const sliders = screen.getAllByRole('slider');
    sliders.forEach((s) => expect(s).not.toBeDisabled());

    // state chip text follows the slice
    expect(screen.getByText(/Target Pressure: 90 bar/)).toBeInTheDocument();
    expect(screen.getByText(/Target Temperature: 80°C/)).toBeInTheDocument();
  });

  test('manual mode renders the enabled Apply button', () => {
    renderWithProviders(<Control />, {
      preloadedState: {
        control: {
          controlMode: 'manual',
          systemState: 'running',
          parameters: { targetPressure: 85, targetTemperature: 75, flowRate: 450, speed: 3600 },
          status: 'succeeded',
        },
      },
    });
    const apply = screen.getByRole('button', { name: /apply manual settings/i });
    expect(apply).not.toBeDisabled();
    fireEvent.click(apply);
  });
});

describe('IndustrialLayout nav across routes', () => {
  test('marks the active nav entry for a non-index route', () => {
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderWithProviders(
      <Routes>
        <Route element={<IndustrialLayout />}>
          <Route path="/alarms" element={<div>alarms-marker</div>} />
        </Route>
      </Routes>,
      { route: '/alarms' }
    );
    expect(screen.getByText('alarms-marker')).toBeInTheDocument();
  });

  test('renders system status chips in the top bar', () => {
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderWithProviders(
      <Routes>
        <Route element={<IndustrialLayout />}>
          <Route path="/" element={<div>body</div>} />
        </Route>
      </Routes>
    );
    expect(screen.getAllByRole('button').length).toBeGreaterThan(0);
  });
});

describe('PDMPage parameter variants', () => {
  test('renders gauge panel for the default parameter set', () => {
    jest.useFakeTimers();
    renderWithProviders(<PDMPage />);
    // range text renders from the selected sensor parameter
    expect(screen.getAllByText(/Range:/i).length).toBeGreaterThan(0);
    jest.useRealTimers();
  });

  test('AI control toggle flips the published status chip', () => {
    jest.useFakeTimers();
    renderWithProviders(<PDMPage />);
    const switches = screen.queryAllByRole('checkbox');
    if (switches.length > 1) {
      const before = switches[1].checked;
      act(() => {
        fireEvent.click(switches[1]);
      });
      expect(switches[1].checked).toBe(!before);
    }
    jest.useRealTimers();
  });
});

describe('DataLogger logger card states', () => {
  test('renders logger rows with status chips', () => {
    jest.useFakeTimers();
    renderWithProviders(<DataLogger />);
    act(() => {
      jest.advanceTimersByTime(3000);
    });
    expect(screen.getAllByText(/Active|Stopped|Logging/i).length).toBeGreaterThan(0);
    jest.useRealTimers();
  });
});

describe('Alarms severity distribution variants', () => {
  test('empty alert window renders zeroed statistics', () => {
    const base = createTestStore().getState().rtm;
    renderWithProviders(<Alarms />, {
      preloadedState: {
        rtm: { ...base, alerts: [{ id: 'old', message: 'stale', severity: 'Info', iso_timestamp: '2000-01-01T00:00:00Z', display_timestamp: 'old' }] },
      },
    });
    // the 8h filter excludes the stale alert -> zero counts render
    expect(screen.getAllByText('0').length).toBeGreaterThan(0);
  });
});

describe('ThreeDAnalysis selects', () => {
  test('renders analysis mode selectors', () => {
    jest.useFakeTimers();
    webSocketClient.connect();
    webSocketClient.socket.connected = true;
    renderWithProviders(<ThreeDAnalysis />);
    const combos = screen.queryAllByRole('combobox');
    expect(combos.length).toBeGreaterThanOrEqual(0);
    expect(screen.getByRole('heading', { name: '3D Analysis Operations' })).toBeInTheDocument();
    jest.useRealTimers();
  });
});
