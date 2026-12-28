import React from 'react';
import {Box, Button, Chip, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography} from '@mui/material';
import {COMPONENTS, asNumber} from './turbineCatalog';

export function simulationComponent(data,id) {
  return data?.mode==='demo' && data.componentFresh ? data.components?.data?.components?.[id] || null : null;
}
export function channelLabel(name) {
  return name.replaceAll('_',' ').replace(/^./,v=>v.toUpperCase());
}
export function reading(channel) {
  const n=asNumber(channel?.value);
  return n===null?'—':n.toLocaleString(undefined,{maximumFractionDigits:2})+' '+(channel.unit||'');
}
export default function ComponentTelemetryTable({data,selected,choose}) {
  const demo=data.mode==='demo';
  return <Box>
    <Typography variant="body2" color="text.secondary" sx={{mb:1}}>{demo
      ? 'LIVE SIMULATION · independent illustrative signals · refresh every 5 seconds · health index is simulated, not an OEM diagnostic.'
      : 'Operational mode · only configured generic sensor channels; no unverified component health is inferred.'}</Typography>
    {demo&&<Chip size="small" label={data.componentFresh?'Live simulation · '+new Date(data.components.data.generated_at).toLocaleTimeString():'Simulation unavailable or stale'} color={data.componentFresh?'info':'warning'} sx={{mb:1}}/>}
    <TableContainer><Table size="small" aria-label="Component telemetry"><TableHead><TableRow><TableCell>Assembly</TableCell><TableCell>Mapped channels</TableCell><TableCell>Temperature</TableCell><TableCell>Component health</TableCell></TableRow></TableHead>
      <TableBody>{COMPONENTS.map(c=>{
        const part=simulationComponent(data,c.id);
        const channels=Object.entries(part?.channels||{});
        const t=c.tags.find(tag=>tag.startsWith('Temperature')), v=t?asNumber(data.dvr.data?.[t]):null;
        const health=asNumber(part?.simulation_health);
        return <TableRow key={c.id} data-component={c.id} hover selected={selected===c.id} sx={{cursor:'pointer'}} onClick={()=>choose(c.id)}>
          <TableCell sx={{minWidth:145}}><Button size="small" sx={{color:'#d7e8f1',textTransform:'none',textAlign:'left',justifyContent:'flex-start',px:0}} onClick={e=>{e.stopPropagation();choose(c.id);}}>{c.name}</Button></TableCell>
          <TableCell>{demo?(channels.length?channels.map(([name,channel])=><Typography key={name} variant="caption" display="block">{channelLabel(name)}: {reading(channel)}</Typography>):'Unavailable'):(c.tags.join(', ')||'Not mapped')}</TableCell>
          <TableCell>{demo?reading(part?.channels?.temperature):v===null?'—':v.toFixed(1)+' °C'+(data.dvrFresh?'':' (stale)')}</TableCell>
          <TableCell>{demo&&health!==null?<Chip size="small" label={health.toFixed(1)+'% sim.'} color="info" variant="outlined"/>:'Not available'}</TableCell>
        </TableRow>;
      })}</TableBody></Table></TableContainer>
  </Box>;
}
