import React from 'react';
import {screen,waitFor} from '@testing-library/react';
import {renderWithProviders} from '../../test-utils';
import {useTwinData} from './useTwinData';
import {TwinEvidence} from './TwinEvidence';
import apiClient from '../../api/apiClient';
jest.mock('../../api/apiClient',()=>({__esModule:true,default:{get:jest.fn()}}));
function Harness(){return <TwinEvidence data={useTwinData()} selected="comp2"/>;}
beforeEach(()=>jest.clearAllMocks());
test('guest sees explicit missing data and no protected API requests',()=>{
 renderWithProviders(<Harness/>);
 expect(screen.getByText(/Sign in to access/)).toBeInTheDocument();
 expect(apiClient.get).not.toHaveBeenCalled();
});
test('authenticated API responses appear with component scope and never imply component RUL',async()=>{
 const now=new Date().toISOString();
 apiClient.get.mockImplementation(path=>Promise.resolve({data:path.includes('dvr')?[{_time:now,Temperature_Out:650,Pressure_Out:9,all_rules_pass:true}]:{rul_value:'28',prediction_time:now,recommendations:[{id:1,component:'Main Bearing',action:'Inspect',urgency:'High'}]}}));
 const defaults=renderWithProviders(<Harness/>,{preloadedState:{auth:{token:'test-only',isAuthenticated:true},rtm:{isConnected:true},rto:{suggestion:{generated_at:now,validated:true,validation_status:'validated',suggestion_text:'Advisory from test fixture',action_value:.7}}}});
 await waitFor(()=>expect(screen.getByText('650 °C')).toBeInTheDocument());
 expect(screen.getByText('28 days')).toBeInTheDocument();
 expect(screen.getByText(/not remaining life for Compressor Stage 2/)).toBeInTheDocument();
 expect(screen.getByText('Advisory from test fixture')).toBeInTheDocument();
 expect(screen.getByText('Main Bearing')).toBeInTheDocument();
 defaults.unmount();
});
