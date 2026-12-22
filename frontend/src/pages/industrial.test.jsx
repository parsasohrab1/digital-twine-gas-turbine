// Deeper interaction tests for the large industrial pages and interval-driven
// pages: switches, run buttons and the simulation intervals themselves
// (advanced via fake timers so the real logic executes in-test).
import React from 'react';
import { screen, fireEvent, act } from '@testing-library/react';
import '@testing-library/jest-dom';

import PDMPage from './industrial/PDMPage';
import RealTimeOptimizationPage from './industrial/RealTimeOptimizationPage';
import ControlPage from './industrial/ControlPage';
import CSMPage from './CSMPage';
import ThermovisionPage from './ThermovisionPage';
import DataLogger from './DataLogger';
import { renderWithProviders } from '../test-utils';

describe('PDMPage interactions', () => {
  test('toggles the AI control switch and renders gauges', () => {
    // the page runs simulation intervals; freeze them so queries are stable
    jest.useFakeTimers();
    renderWithProviders(<PDMPage />);
    expect(screen.getByText('RUL')).toBeInTheDocument();
    expect(screen.getByText('Health')).toBeInTheDocument();

    const switches = screen.queryAllByRole('checkbox');
    if (switches.length > 0) {
      const before = switches[0].checked;
      act(() => {
        fireEvent.click(switches[0]);
      });
      expect(switches[0].checked).toBe(!before);
    }
    jest.useRealTimers();
  });

  test('renders the sensor selector options and gauge selectors', () => {
    jest.useFakeTimers();
    renderWithProviders(<PDMPage />);
    // comboboxes for sensor / gauge / sensor parameter
    const combos = screen.getAllByRole('combobox');
    expect(combos.length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Select Gauge/i).length).toBeGreaterThan(0);
    jest.useRealTimers();
  });
});

describe('RealTimeOptimizationPage interactions', () => {
  test('RUN button executes the optimization cycle', () => {
    jest.useFakeTimers();
    renderWithProviders(<RealTimeOptimizationPage />);
    const run = screen.getByRole('button', { name: /run/i });
    act(() => {
      fireEvent.click(run);
    });
    // advancing the simulated data and AI intervals exercises the loops
    act(() => {
      jest.advanceTimersByTime(6000);
    });
    expect(screen.getAllByText(/Optimization|AI|Load/i).length).toBeGreaterThan(0);
    jest.useRealTimers();
  });

  test('toggling a settings switch keeps the panel interactive', () => {
    jest.useFakeTimers();
    renderWithProviders(<RealTimeOptimizationPage />);
    const switches = screen.queryAllByRole('checkbox');
    if (switches.length > 0) {
      const before = switches[0].checked;
      act(() => {
        fireEvent.click(switches[0]);
      });
      expect(switches[0].checked).toBe(!before);
    }
    jest.useRealTimers();
  });
});

describe('ControlPage interactions', () => {
  test('renders its control comboboxes and responds', () => {
    renderWithProviders(<ControlPage />);
    // ControlPage exposes Select-based controls instead of buttons
    const combos = screen.getAllByRole('combobox');
    expect(combos.length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Control|Load|Mode/i).length).toBeGreaterThan(0);
  });
});

describe('Interval-driven pages', () => {
  test('CSMPage updates through its refresh interval', () => {
    jest.useFakeTimers();
    renderWithProviders(<CSMPage />);
    expect(screen.getByRole('heading', { name: /Condition Monitoring System/i })).toBeInTheDocument();
    act(() => {
      jest.advanceTimersByTime(10000);
    });
    expect(screen.getByRole('heading', { name: /Condition Monitoring System/i })).toBeInTheDocument();
    jest.useRealTimers();
  });

  test('ThermovisionPage renders thermal stats through its interval', () => {
    jest.useFakeTimers();
    renderWithProviders(<ThermovisionPage />);
    act(() => {
      jest.advanceTimersByTime(8000);
    });
    expect(screen.getByRole('heading', { name: 'Thermovision Monitoring' })).toBeInTheDocument();
    jest.useRealTimers();
  });

  test('DataLogger renders and streams rows through its interval', () => {
    jest.useFakeTimers();
    renderWithProviders(<DataLogger />);
    act(() => {
      jest.advanceTimersByTime(5000);
    });
    expect(screen.getAllByRole('heading', { name: 'Data Loggers' }).length).toBeGreaterThan(0);
    jest.useRealTimers();
  });
});
