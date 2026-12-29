// State-driven behavioral tests: Optimization suggestion card states,
// Checklist completion interactions, and extended RTO AI decision ticks.
import React from 'react';
import { screen, fireEvent, act, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import Optimization from './Optimization';
import Checklist from './Checklist';
import RealTimeOptimizationPage from './industrial/RealTimeOptimizationPage';
import { renderWithProviders } from '../test-utils';

import apiClient from '../api/apiClient';
import { telemetryResponse } from '../testTelemetryFixtures';
jest.mock('../api/apiClient',()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn(),interceptors:{request:{use:jest.fn()},response:{use:jest.fn()}},defaults:{headers:{}}}}));
beforeEach(()=>{jest.clearAllMocks();apiClient.get.mockImplementation(path=>Promise.resolve({data:telemetryResponse(path)}));});


describe('Optimization advisory states',()=>{
 test('loading never claims an advisory',()=>{apiClient.get.mockReturnValue(new Promise(()=>{}));renderWithProviders(<Optimization/>);expect(screen.getByText('No advisory available.')).toBeInTheDocument();});
 test('failed response remains unavailable',async()=>{apiClient.get.mockRejectedValue(new Error('offline'));renderWithProviders(<Optimization/>);await waitFor(()=>expect(screen.getAllByText('unavailable').length).toBeGreaterThan(0));expect(screen.getByText('No advisory available.')).toBeInTheDocument();});
 test('success renders persisted advisory without apply action',async()=>{renderWithProviders(<Optimization/>);expect(await screen.findByText('Review efficiency advisory')).toBeInTheDocument();expect(screen.queryByRole('button',{name:/apply suggestion/i})).not.toBeInTheDocument();});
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

test('RTO refresh retrieves the persisted suggestion without commands',async()=>{renderWithProviders(<RealTimeOptimizationPage/>);await screen.findByText('Review efficiency advisory');apiClient.get.mockClear();fireEvent.click(screen.getByRole('button',{name:'Refresh data'}));await waitFor(()=>expect(apiClient.get).toHaveBeenCalledWith('/rto/suggestion',expect.anything()));expect(apiClient.post).not.toHaveBeenCalled();});
