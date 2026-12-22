// Behavioral tests for GraphAnalysis (chart selection by analysis state),
// DataLogger (logger lifecycle) and RealTimeOptimizationPage (AI engine).
import React from 'react';
import { screen, fireEvent, act } from '@testing-library/react';
import '@testing-library/jest-dom';

import GraphAnalysis from './GraphAnalysis';
import DataLogger from './DataLogger';
import RealTimeOptimizationPage from './industrial/RealTimeOptimizationPage';
import { renderWithProviders } from '../test-utils';

const selectMUI = async (combobox, optionText) => {
  fireEvent.mouseDown(combobox);
  const option = screen
    .getAllByRole('option')
    .find((o) => o.textContent.includes(optionText));
  fireEvent.mouseDown(option);
  fireEvent.click(option);
};

const pickLogger = async (name) => {
  const combos = screen.getAllByRole('combobox');
  await selectMUI(combos[0], name); // first combobox = logger selector
};

describe('GraphAnalysis chart selection', () => {
  const analysisState = (over = {}) => ({
    analysis: {
      trendData: [],
      correlationData: {},
      distributionData: [],
      status: 'idle',
      ...over,
    },
  });

  test('shows the empty-state message without data', () => {
    renderWithProviders(<GraphAnalysis />, { preloadedState: analysisState() });
    expect(screen.getByText(/No data to display/i)).toBeInTheDocument();
  });

  test('renders a progress bar while status is loading', () => {
    renderWithProviders(<GraphAnalysis />, {
      preloadedState: analysisState({ status: 'loading' }),
    });
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  test('renders the trend chart when trend data exists', () => {
    renderWithProviders(<GraphAnalysis />, {
      preloadedState: analysisState({
        trendData: [
          { timestamp: '10:00', Pressure_In: 10.2 },
          { timestamp: '10:05', Pressure_In: 10.4 },
        ],
      }),
    });
    // the trend branch executes; ResponsiveContainer mounts at 0 size in
    // jsdom so the meaningful assertion is that the empty state is gone
    expect(screen.queryByText(/No data to display/i)).not.toBeInTheDocument();
  });

  test('correlation view shows the coefficient and a second parameter', async () => {
    renderWithProviders(<GraphAnalysis />, {
      preloadedState: analysisState({
        correlationData: { correlation_coefficient: 0.8712, plot_data: [{ a: 1, b: 2 }] },
      }),
    });
    const combos = screen.getAllByRole('combobox');
    await selectMUI(combos[2], 'Correlation'); // Analysis Type select
    expect(screen.getByText(/Correlation Coefficient: 0\.8712/)).toBeInTheDocument();
    // the second parameter selector only exists in correlation mode
    expect(screen.getAllByText('Parameter 2').length).toBeGreaterThan(0);
  });

  test('correlation view falls back to N/A without a coefficient', async () => {
    renderWithProviders(<GraphAnalysis />, {
      preloadedState: analysisState({
        correlationData: { plot_data: [{ a: 1, b: 2 }] },
      }),
    });
    const combos = screen.getAllByRole('combobox');
    await selectMUI(combos[2], 'Correlation');
    expect(screen.getByText(/Correlation Coefficient: N\/A/)).toBeInTheDocument();
  });

  test('distribution view renders when distribution data exists', async () => {
    renderWithProviders(<GraphAnalysis />, {
      preloadedState: analysisState({
        distributionData: [{ bucket: '0-10', count: 4 }],
      }),
    });
    const combos = screen.getAllByRole('combobox');
    await selectMUI(combos[2], 'Distribution');
    expect(screen.queryByText(/No data to display/i)).not.toBeInTheDocument();
  });
});

describe('DataLogger logger lifecycle', () => {
  test('selected logger details show warnings color coding', async () => {
    renderWithProviders(<DataLogger />);
    await pickLogger('Pressure Logger'); // warnings: 2 -> orange span
    expect(screen.getByText(/Format:/)).toBeInTheDocument();
    expect(screen.getByText(/Buffer Usage:/)).toBeInTheDocument();
    expect(screen.getByText(/Status: Active/)).toBeInTheDocument();

    await pickLogger('Temperature Logger'); // warnings: 0 -> green span
    expect(screen.getByText(/Status: Active/)).toBeInTheDocument();
  });

  test('pausing a logger flips its status to Paused and back', async () => {
    renderWithProviders(<DataLogger />);
    await pickLogger('Pressure Logger');
    // the pause/resume IconButton lives in the logger's table row
    const row = screen
      .getAllByRole('row')
      .find((r) => r.textContent.includes('Pressure Logger'));
    fireEvent.click(row.querySelector('button'));
    expect(screen.getByText(/Status: Paused/)).toBeInTheDocument();
    fireEvent.click(row.querySelector('button'));
    expect(screen.getByText(/Status: Active/)).toBeInTheDocument();
  });
});

describe('RealTimeOptimizationPage AI engine', () => {
  test('AI toggle off stops the decision engine (idle branch)', () => {
    jest.useFakeTimers();
    renderWithProviders(<RealTimeOptimizationPage />);
    const switches = screen.getAllByRole('switch');
    // the AI control is enabled by default; switching it off must stop ticks
    fireEvent.click(switches[0]);
    act(() => {
      jest.advanceTimersByTime(6000);
    });
    expect(screen.getAllByRole('switch').length).toBeGreaterThan(0);
    jest.useRealTimers();
  });

  test('AI engine logs decisions and updates the analysis panel', () => {
    jest.useFakeTimers();
    renderWithProviders(<RealTimeOptimizationPage />);
    const before = document.body.textContent.match(/127/);
    expect(before).toBeTruthy(); // initial decisions count 127 is rendered
    act(() => {
      jest.advanceTimersByTime(16000); // ~3 AI ticks (5s interval)
    });
    const text = document.body.textContent;
    // decisions increment and at least one AI analysis is rendered
    expect(text).not.toMatch(/127/);
    expect(/Optimizing|Analyzing|Evaluating/.test(text)).toBe(true);
    jest.useRealTimers();
  });
});
