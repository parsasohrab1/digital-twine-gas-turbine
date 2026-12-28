import React from 'react';
import {screen,waitFor} from '@testing-library/react';
import {renderWithProviders} from '../../test-utils';
import {useTwinData} from './useTwinData';
import {TwinEvidence} from './TwinEvidence';
import apiClient from '../../api/apiClient';
jest.mock('../../api/apiClient',()=>({__esModule:true,default:{get:jest.fn()}}));
function Harness(){return <TwinEvidence data={useTwinData()} selected="comp2"/>;}
beforeEach(()=>jest.clearAllMocks());
test('guest requests only labeled read-only demo endpoints',async()=>{
 const now='2024-01-01T00:00:00Z';
 const fixtures={dvr:[{_time:now,Pressure_Out:9}],rul:{prediction_time:now,rul_value:28},
   rto:{generated_at:now,suggestion_text:'Example advisory'},pdm:{recommendations:[{id:1,action:'Example inspection'}]}};
 apiClient.get.mockImplementation(path=>Promise.resolve({data:{mode:'demo',source:'static_synthetic_fixture',read_only:true,plant_data:false,data:fixtures[path.split('/').pop()]}}));
 renderWithProviders(<Harness/>);
 await waitFor(()=>expect(screen.getByText('Example advisory')).toBeInTheDocument());
 expect(screen.getByText('28 days')).toBeInTheDocument();
 expect(screen.getByText('Example inspection')).toBeInTheDocument();
 expect(screen.queryByText(/Sign in to access/)).not.toBeInTheDocument();
 expect(apiClient.get.mock.calls.map(([url])=>url)).toEqual(['/demo/dvr','/demo/rul','/demo/rto','/demo/pdm','/demo/components']);
});
test('missing or unlabeled demo data stays unavailable',async()=>{
 apiClient.get.mockResolvedValue({data:{rul_value:999}});
 renderWithProviders(<Harness/>);
 await waitFor(()=>expect(apiClient.get).toHaveBeenCalledTimes(5));
 expect(screen.queryByText('999 days')).not.toBeInTheDocument();
 expect(screen.getByText('No maintenance recommendations received.')).toBeInTheDocument();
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
