// Behavioral tests for the ThreeDAnalysis page: component table selection,
// detail panel visibility and the heatmap/labels switches. All state-driven,
// no network access.
import React from 'react';
import { screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';

import ThreeDAnalysis from './ThreeDAnalysis';
import { renderWithProviders } from '../test-utils';

const rowOf = (name) =>
  screen
    .getAllByText(name)
    .map((el) => el.closest('tr'))
    .find(Boolean);

describe('ThreeDAnalysis interactions', () => {
  test('renders the component table with all modeled stages', () => {
    renderWithProviders(<ThreeDAnalysis />);
    expect(rowOf('Inlet Guide Vanes')).toBeInTheDocument();
    expect(rowOf('Compressor Stage 2')).toBeInTheDocument();
    expect(rowOf('Combustion Chamber')).toBeInTheDocument();
  });

  test('selecting a row opens the detail panel for the chosen component', () => {
    renderWithProviders(<ThreeDAnalysis />);
    expect(screen.queryByText(/Temp:/)).not.toBeInTheDocument();

    fireEvent.click(rowOf('Compressor Stage 2'));
    // detail panel for the selected component becomes visible
    expect(screen.getAllByText(/Temp:/).length).toBeGreaterThan(0);

    // switching the selection to a Normal component keeps the panel in sync
    fireEvent.click(rowOf('Inlet Guide Vanes'));
    expect(screen.getAllByText(/420.0/).length).toBeGreaterThan(0);
  });

  test('heatmap and labels switches toggle their state', () => {
    renderWithProviders(<ThreeDAnalysis />);
    const switches = screen.getAllByRole('switch');
    expect(switches.length).toBeGreaterThanOrEqual(2);
    const checkedOf = (el) => {
      const input = el.querySelector('input') || el;
      return input.checked;
    };
    const before = switches.map(checkedOf);
    fireEvent.click(switches[0]);
    const after = switches.map(checkedOf);
    expect(after[0]).not.toBe(before[0]);
  });
});
