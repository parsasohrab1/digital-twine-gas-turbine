// Behavioral tests for PDMPage's diagnostic analysis engine and the AI
// control monitor: real thresholds (95% critical / 85% warning / 75% info)
// drive the expected user-visible decisions and issues. Fake timers make the
// 2s analysis step and the 5s AI monitor tick deterministic in jsdom.
import React from 'react';
import { screen, fireEvent, act } from '@testing-library/react';
import '@testing-library/jest-dom';

import PDMPage from './PDMPage';
import { renderWithProviders } from '../../test-utils';

const SENSOR_LOCATIONS = {
  Sensor_1: 'Compressor Stage 1',
  Sensor_2: 'Turbine Section',
  Sensor_3: 'Combustion Zone',
  Sensor_4: 'Exhaust Outlet',
  Sensor_5: 'Main Bearing Assembly',
  Sensor_6: 'Generator Section',
};

const selectSensor = (sensorKey) => {
  const combos = screen.getAllByRole('combobox');
  fireEvent.mouseDown(combos[0]); // first combobox = sensor selector
  const option = screen
    .getAllByRole('option')
    .find((o) => o.textContent.includes(sensorKey));
  fireEvent.mouseDown(option);
  fireEvent.click(option);
  // the Sensor Info card must now show the chosen sensor's location
  expect(screen.getByText(`Location: ${SENSOR_LOCATIONS[sensorKey]}`)).toBeInTheDocument();
};

const runAnalysis = () => {
  fireEvent.click(screen.getByRole('button', { name: /RUN ANALYSIS|RE-RUN/i }));
  act(() => {
    jest.advanceTimersByTime(2100); // analysis completes after its 2s step
  });
};

const enableAI = () => {
  fireEvent.click(screen.getByRole('switch')); // the AI Control switch
  act(() => {
    jest.advanceTimersByTime(5100); // one AI monitor tick (5s interval)
  });
};

describe('PDMPage diagnostic analysis', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });
  afterEach(() => {
    jest.useRealTimers();
  });

  test('turbine sensor: three params in the 80-95% warning band -> 85% Good', () => {
    renderWithProviders(<PDMPage />); // default sensor is Sensor_2 (turbine)
    runAnalysis();
    // parameters (value/max): pressure 85.02%, speed 89.06%, torque 82.25%
    // are all in the 80-95% warning band; temperature 60% is healthy
    expect(screen.getAllByText(/Warning level/i).length).toBe(3);
    expect(screen.getByText(/Pressure: Warning level \(850\.2 kPa\)/)).toBeInTheDocument();
    // health 100 - 3*5 = 85 -> Good
    expect(screen.getByText(/85% \(Good\)/)).toBeInTheDocument();
  });

  test('compressor sensor: two warnings still keep status Excellent', () => {
    renderWithProviders(<PDMPage />);
    selectSensor('Sensor_1'); // pressure 92.09% + flow rate 82.18% breach 80%
    runAnalysis();
    expect(screen.getAllByText(/Warning level/i).length).toBe(2);
    expect(screen.getByText(/90% \(Excellent\)/)).toBeInTheDocument();
  });
});

describe('PDMPage AI control monitor', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });
  afterEach(() => {
    jest.useRealTimers();
  });

  test('AI applies preventive measures on an 85-95% warning parameter', () => {
    renderWithProviders(<PDMPage />); // Sensor_2 pressure 85.02%, speed 89.06%
    enableAI();
    expect(screen.getAllByText(/Preventive Measures Applied/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/WARNING: Pressure at 850\.2kPa/i)).toBeInTheDocument();
    expect(screen.getByText(/WARNING: Rotational Speed at 2850\.0RPM/i)).toBeInTheDocument();
  });

  test('AI logs INFO recommendations inside the safe 75-85% band', () => {
    renderWithProviders(<PDMPage />);
    selectSensor('Sensor_1'); // humidity 78.1% and flow rate 82.2% of range
    enableAI();
    // recommendations report the raw reading; the INFO band is 75-85% of max
    expect(screen.getByText(/INFO: Humidity at 62\.5%/i)).toBeInTheDocument();
    expect(screen.getByText(/INFO: Flow Rate at 45\.2kg\/s/i)).toBeInTheDocument();
    // sensor pressure (92.09% of range) is above the warning threshold
    expect(screen.getByText(/WARNING: Pressure at 101\.3kPa/i)).toBeInTheDocument();
  });

  test('switching AI off removes the live status card', () => {
    renderWithProviders(<PDMPage />);
    enableAI();
    expect(screen.getByText(/Status:/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('switch'));
    act(() => {
      jest.advanceTimersByTime(100);
    });
    // the live Status/Confidence card renders only while AI is enabled
    expect(screen.queryByText(/Status:/i)).not.toBeInTheDocument();
    // the rest of the page stays mounted
    expect(screen.getByRole('button', { name: /RUN ANALYSIS|RE-RUN/i })).toBeInTheDocument();
  });
});
