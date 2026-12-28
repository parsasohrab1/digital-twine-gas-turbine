import React from 'react';
import {screen, within, fireEvent} from '@testing-library/react';
import {renderWithProviders} from '../../test-utils';
import ComponentTelemetryTable from './ComponentTelemetryTable';
import {COMPONENTS} from './turbineCatalog';

const components = Object.fromEntries(COMPONENTS.map((c,i)=>[c.id,{
 channels:{temperature:{value:20+i,unit:'°C'},pressure:{value:1+i,unit:'bar'},vibration:{value:2,unit:'mm/s'}},
 simulation_health:95+i/10
}]));
const base = {mode:'demo',componentFresh:true,components:{data:{generated_at:new Date().toISOString(),components}},dvr:{data:null}};
test('all nine rows contain named distinct simulated channel values and clickable assembly',()=>{
 const choose=jest.fn();
 renderWithProviders(<ComponentTelemetryTable data={base} choose={choose}/>);
 const rows=screen.getAllByRole('row').slice(1);
 expect(rows).toHaveLength(9);
 rows.forEach((row,i)=>{
   expect(within(row).getByRole('button',{name:COMPONENTS[i].name})).toBeInTheDocument();
   expect(within(row).getByText((95+i/10).toFixed(1)+'% sim.')).toBeInTheDocument();
   expect(within(row).getByText((20+i)+' °C')).toBeInTheDocument();
 });
 fireEvent.click(within(rows[3]).getByRole('button'));
 expect(choose).toHaveBeenCalledWith('combustion');
});
test('stale or operational mode never substitutes model values',()=>{
 const {rerender}=renderWithProviders(<ComponentTelemetryTable data={{...base,componentFresh:false}} choose={()=>{}}/>);
 expect(screen.queryByText('95.0% sim.')).not.toBeInTheDocument();
 expect(screen.getAllByText('Not available')).toHaveLength(9);
 rerender(<ComponentTelemetryTable data={{...base,mode:'operational'}} choose={()=>{}}/>);
 expect(screen.queryByText('95.0% sim.')).not.toBeInTheDocument();
});
