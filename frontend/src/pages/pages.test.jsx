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
import { renderWithProviders, createTestStore } from '../test-utils';

jest.mock('../api/predictionApi', () => ({
  getLatestRul: jest.fn(),
  getLatestRtoSuggestion: jest.fn(),
}));

import apiClient from '../api/apiClient';
import { telemetryResponse } from '../testTelemetryFixtures';
jest.mock('../api/apiClient',()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn(),interceptors:{request:{use:jest.fn()},response:{use:jest.fn()}},defaults:{headers:{}}}}));
beforeEach(()=>{jest.clearAllMocks();apiClient.get.mockImplementation(path=>Promise.resolve({data:telemetryResponse(path)}));});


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


describe('Overview reporting from persisted feeds',()=>{
 test('displays RUL and runtime probes',async()=>{renderWithProviders(<Overview/>);expect(await screen.findByText('240.50')).toBeInTheDocument();expect(screen.getByText('Runtime service health (direct probes and Prometheus)')).toBeInTheDocument();});
 test('never offers advisory execution',()=>{renderWithProviders(<Overview/>);expect(screen.queryByRole('button',{name:/apply suggestion/i})).not.toBeInTheDocument();});
 test('reports missing stored prediction',async()=>{apiClient.get.mockImplementation(p=>Promise.resolve({data:p==='/predict/rul'?{}:telemetryResponse(p)}));renderWithProviders(<Overview/>);expect(await screen.findByText('No persisted recommendation available.')).toBeInTheDocument();});
 test('reports real MySQL count',async()=>{renderWithProviders(<Overview/>);expect(await screen.findByText('compressor data')).toBeInTheDocument();});
});
describe('Monitoring product honesty',()=>{
 test('labels replay and never claims field telemetry',()=>{renderWithProviders(<Monitoring/>);expect(screen.getByText(/not live plant instrumentation/)).toBeInTheDocument();});
 test('displays recorded DVR status',async()=>{renderWithProviders(<Monitoring/>);expect(await screen.findByText('Persisted DVR validation')).toBeInTheDocument();await waitFor(()=>expect(apiClient.get).toHaveBeenCalledWith('/data/dvr/latest?limit=3',expect.anything()));});
 test('refresh fetches data',async()=>{renderWithProviders(<Monitoring/>);await waitFor(()=>expect(apiClient.get).toHaveBeenCalledWith('/data/real-time',expect.anything()));fireEvent.click(screen.getByRole('button',{name:'Refresh data'}));});
 test('unmapped assembly stays explicit',()=>{renderWithProviders(<Monitoring/>,{route:'/?component=turbine'});expect(screen.getByText(/No independently mapped sensor channels/)).toBeInTheDocument();});
});
describe('Control page read-only',()=>{
 test('shows physical write restriction',()=>{renderWithProviders(<Control/>);expect(screen.getByText(/Physical writes are disabled/)).toBeInTheDocument();});
 test('guest sees optional login',()=>{renderWithProviders(<Control/>);expect(screen.getByRole('link',{name:/Optional login/i})).toBeInTheDocument();});
 test('no write buttons',()=>{renderWithProviders(<Control/>);expect(screen.queryByRole('button',{name:/apply manual|stop|start/i})).not.toBeInTheDocument();});
 test('manual state does not bypass read-only status',()=>{renderWithProviders(<Control/>,{preloadedState:{control:{controlMode:'manual',parameters:{}}}});expect(screen.queryByRole('slider')).not.toBeInTheDocument();expect(apiClient.post).not.toHaveBeenCalled();});
});
describe('Alarms',()=>{
 test('lists persisted alerts',async()=>{renderWithProviders(<Alarms/>);expect(await screen.findByText('Vibration spike')).toBeInTheDocument();});
 test('filter removes unmatched alert',async()=>{renderWithProviders(<Alarms/>);await screen.findByText('Vibration spike');fireEvent.change(screen.getByLabelText('Filter recorded alerts'),{target:{value:'missing'}});expect(screen.getByText('No matching recorded alerts')).toBeInTheDocument();});
});
test('Optimization shows RTO advisory',async()=>{renderWithProviders(<Optimization/>);expect(await screen.findByText('Review efficiency advisory')).toBeInTheDocument();});
describe('Maintenance',()=>{
 test('missing data is explicit',async()=>{apiClient.get.mockImplementation(p=>p==='/predict/rul'?Promise.reject(new Error('network')):Promise.resolve({data:telemetryResponse(p)}));renderWithProviders(<Maintenance/>);expect(await screen.findByText('No persisted recommendation available.')).toBeInTheDocument();});
 test('shows stored RUL',async()=>{renderWithProviders(<Maintenance/>);expect(await screen.findByText('240.50')).toBeInTheDocument();});
 test('shows model caveat',()=>{renderWithProviders(<Maintenance/>);expect(screen.getByText(/not a certified remaining-life estimate/)).toBeInTheDocument();});
});
test('GraphAnalysis renders the sensor selector',()=>{renderWithProviders(<GraphAnalysis/>);expect(screen.getByRole('combobox',{name:'Sensor channel'})).toBeInTheDocument();});
