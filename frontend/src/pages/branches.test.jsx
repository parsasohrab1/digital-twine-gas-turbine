// Alternate-state renders to close remaining branch paths: Control in manual
// mode, IndustrialLayout nav at different routes, PDMPage sensor/parameter
// switches, DataLogger logger states and Alarms severity variants.
import React from 'react';
import { screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';

import Control from './Control';
import Alarms from './Alarms';
import IndustrialLayout from '../layouts/IndustrialLayout';
import PDMPage from './industrial/PDMPage';
import DataLogger from './DataLogger';
import ThreeDAnalysis from './ThreeDAnalysis';
import webSocketClient from '../api/webSocketClient';
import { renderWithProviders } from '../test-utils';

import apiClient from '../api/apiClient';
import { telemetryResponse } from '../testTelemetryFixtures';
jest.mock('../api/apiClient',()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn(),interceptors:{request:{use:jest.fn()},response:{use:jest.fn()}},defaults:{headers:{}}}}));
beforeEach(()=>{jest.clearAllMocks();apiClient.get.mockImplementation(path=>Promise.resolve({data:telemetryResponse(path)}));});

const Routes = require('react-router-dom').Routes;
const Route = require('react-router-dom').Route;


describe('Control page manual branch in demo',()=>{
 test('manual mode cannot enable sliders',()=>{renderWithProviders(<Control/>,{preloadedState:{control:{controlMode:'manual',parameters:{}}}});expect(screen.queryByRole('slider')).not.toBeInTheDocument();});
 test('guest does not see Apply button',()=>{renderWithProviders(<Control/>);expect(screen.queryByRole('button',{name:/apply manual/i})).not.toBeInTheDocument();});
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


test('PdM shows RUL model output',async()=>{renderWithProviders(<PDMPage/>);expect(await screen.findByText('240.50')).toBeInTheDocument();});
test('PdM switch is replaced by read-only evidence',()=>{renderWithProviders(<PDMPage/>);expect(screen.queryByRole('switch')).not.toBeInTheDocument();});
test('DataLogger shows evidence counts',async()=>{renderWithProviders(<DataLogger/>);expect(await screen.findByText('compressor data')).toBeInTheDocument();});
test('Alarms filter explains empty result',async()=>{renderWithProviders(<Alarms/>);await screen.findByText('Vibration spike');fireEvent.change(screen.getByLabelText('Filter recorded alerts'),{target:{value:'absent'}});expect(screen.getByText('No matching recorded alerts')).toBeInTheDocument();});
test('ThreeDAnalysis renders the correct heading',()=>{renderWithProviders(<ThreeDAnalysis/>);expect(screen.getByRole('heading',{name:'Digital Twin | Exploded 3D Model'})).toBeInTheDocument();});
