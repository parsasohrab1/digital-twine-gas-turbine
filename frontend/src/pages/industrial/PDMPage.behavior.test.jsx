import React from 'react';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test-utils';
import { telemetryResponse } from '../../testTelemetryFixtures';
import apiClient from '../../api/apiClient';
jest.mock('../../api/apiClient',()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
beforeEach(()=>{jest.clearAllMocks();apiClient.get.mockImplementation(path=>Promise.resolve({data:telemetryResponse(path)}));});

import PDMPage from './PDMPage';
test('RUL is read from API',async()=>{renderWithProviders(<PDMPage/>);expect(await screen.findByText('240.50')).toBeInTheDocument();});
test('recommendations come from the persisted model',async()=>{renderWithProviders(<PDMPage/>);expect(await screen.findByText('Bearing: Inspect')).toBeInTheDocument();});
test('missing RUL stays unavailable',async()=>{apiClient.get.mockImplementation(path=>Promise.resolve({data:path==='/predict/rul'?{}:telemetryResponse(path)}));renderWithProviders(<PDMPage/>);expect(await screen.findByText('No persisted recommendation available.')).toBeInTheDocument();expect(screen.queryByText('240.50')).not.toBeInTheDocument();});
test('unmapped bearings do not get fabricated sensor values',()=>{renderWithProviders(<PDMPage/>);expect(screen.getByText(/No independently mapped sensor channels/)).toBeInTheDocument();});
test('refresh uses only GET and does not apply maintenance actions',async()=>{renderWithProviders(<PDMPage/>);await screen.findByText('240.50');apiClient.get.mockClear();fireEvent.click(screen.getByRole('button',{name:'Refresh data'}));await waitFor(()=>expect(apiClient.get).toHaveBeenCalledWith('/predict/rul',expect.anything()));expect(apiClient.post).not.toHaveBeenCalled();});
