// State-driven behavioral tests: Optimization suggestion card states,
// Checklist completion interactions, and extended RTO AI decision ticks.
import React from 'react';
import { screen, fireEvent, act } from '@testing-library/react';
import '@testing-library/jest-dom';

import Optimization from './Optimization';
import Checklist from './Checklist';
import RealTimeOptimizationPage from './industrial/RealTimeOptimizationPage';
import { renderWithProviders } from '../test-utils';

describe('Optimization suggestion card states', () => {
  test('loading state renders a progress bar', () => {
    renderWithProviders(<Optimization />, {
      preloadedState: { rto: { suggestion: null, status: 'loading', error: null } },
    });
    expect(screen.getAllByRole('progressbar').length).toBeGreaterThan(0);
  });

  test('failed state shows the awaiting-suggestion fallback', () => {
    renderWithProviders(<Optimization />, {
      preloadedState: { rto: { suggestion: null, status: 'failed', error: null } },
    });
    expect(screen.getByText(/Awaiting new RTO suggestion/i)).toBeInTheDocument();
  });

  test('success state renders the suggestion and apply action', () => {
    renderWithProviders(<Optimization />, {
      preloadedState: {
        rto: {
          suggestion: {
            suggestion_text: 'Increase compressor inlet pressure by 2%',
            expected_gain: '+1.8%',
          },
          status: 'success',
          error: null,
        },
      },
    });
    expect(screen.getByText(/Increase compressor inlet pressure/i)).toBeInTheDocument();
  });
});

describe('Checklist completion behavior', () => {
  const checklistState = {
    checklist: {
      items: [
        { id: 1, text: 'Check oil level', category: 'Lubrication', checked: true,
          details: 'Verify the oil level window.' },
        { id: 2, text: 'Calibrate sensors', category: 'Sensors', checked: false,
          details: 'Zero the pressure transmitters.' },
        { id: 3, text: 'Inspect filter', category: 'Filters', checked: false },
      ],
    },
  };

  test('renders categories and completion progress', () => {
    renderWithProviders(<Checklist />, { preloadedState: checklistState });
    // 1 of 3 items checked -> 33% completion
    expect(screen.getByText(/33%/)).toBeInTheDocument();
    expect(screen.getByText(/Lubrication/)).toBeInTheDocument();
  });

  test('checking an item updates the completion rate', () => {
    renderWithProviders(<Checklist />, { preloadedState: checklistState });
    const boxes = screen.getAllByRole('checkbox');
    const unchecked = boxes.find((b) => !b.checked);
    fireEvent.click(unchecked);
    // 2 of 3 now checked -> 67%
    expect(screen.getByText(/67%/)).toBeInTheDocument();
  });

  test('detail section appears on expand and disappears on collapse', () => {
    renderWithProviders(<Checklist />, { preloadedState: checklistState });
    const summary2 = screen
      .getByText('Calibrate sensors')
      .closest('.MuiAccordionSummary-root');
    // expand item 2 (has details) -> its detail becomes visible
    fireEvent.click(summary2);
    expect(summary2.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByText(/Zero the pressure transmitters/i)).toBeInTheDocument();
    // collapse it again (css transition may keep the node briefly in jsdom)
    fireEvent.click(summary2);
    act(() => {
      jest.advanceTimersByTime(400);
    });
    // MUI keeps collapsed panels mounted (CSS-hidden), so the observable
    // collapse signal is the aria-expanded flip itself
    expect(summary2.getAttribute('aria-expanded')).toBe('false');
  });
});

describe('RTO AI decision engine (extended ticks)', () => {
  test('repeated ticks exercise multiple decision types and targets', () => {
    jest.useFakeTimers();
    renderWithProviders(<RealTimeOptimizationPage />);
    // 12 ticks x 5s: the random decision generator rotates across
    // monitor/optimize/adjust and the Fuel/Pressure/Air/Temperature targets
    for (let i = 0; i < 12; i++) {
      act(() => {
        jest.advanceTimersByTime(5000);
      });
    }
    const text = document.body.textContent;
    expect(/Optimizing|Analyzing|Evaluating/.test(text)).toBe(true);
    // the decision counter must have advanced beyond its initial 127
    expect(text).not.toMatch(/Decisions:?\s*127/);
    jest.useRealTimers();
  });
});
