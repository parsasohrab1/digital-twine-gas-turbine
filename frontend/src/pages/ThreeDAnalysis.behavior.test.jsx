import React from 'react';
import { screen, fireEvent, within } from '@testing-library/react';
import { renderWithProviders } from '../test-utils';
import { telemetryResponse } from '../testTelemetryFixtures';
import apiClient from '../api/apiClient';
jest.mock('../api/apiClient',()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
beforeEach(()=>{jest.clearAllMocks();apiClient.get.mockImplementation(path=>Promise.resolve({data:telemetryResponse(path)}));});

import ThreeDAnalysis from './ThreeDAnalysis';
jest.mock('../components/3d/ExplodedGasTurbineViewer',()=>({__esModule:true,default:()=>require("react").createElement("canvas",{"aria-label":"Interactive exploded 3D gas turbine model"})}));
test('assembly table includes mapped and unmapped stages',()=>{renderWithProviders(<ThreeDAnalysis/>);const table=screen.getByRole('table',{name:'SGT400 assembly telemetry mapping'});expect(within(table).getByRole('button',{name:'Inlet / IGV'})).toBeInTheDocument();expect(within(table).getByRole('button',{name:'Compressor'})).toBeInTheDocument();expect(within(table).getByRole('button',{name:'Combustion chamber'})).toBeInTheDocument();});
test('selecting turbine keeps the absence of independent sensors explicit',()=>{renderWithProviders(<ThreeDAnalysis/>);const table=screen.getByRole('table',{name:'SGT400 assembly telemetry mapping'});fireEvent.click(within(table).getByRole('button',{name:'Turbine stages'}));expect(screen.getByText(/No independent sensor mapping for this assembly/)).toBeInTheDocument();expect(screen.getAllByRole('link',{name:'DVR'})[0]).toHaveAttribute('href','/dvr?component=turbine');});
test('rotor illustration toggles, without claiming actual RPM',()=>{renderWithProviders(<ThreeDAnalysis/>);fireEvent.click(screen.getByRole('button',{name:'Start rotor illustration'}));expect(screen.getByRole('button',{name:'Stop rotor illustration'})).toBeInTheDocument();expect(screen.getByText(/actual shaft RPM is not available/i)).toBeInTheDocument();expect(screen.getByRole('slider',{name:'Exploded view amount'})).toBeInTheDocument();});
