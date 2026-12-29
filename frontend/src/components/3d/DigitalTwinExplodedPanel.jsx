import React, { useMemo, useState } from 'react';
import { Alert, Box, Button, Card, CardContent, Chip, Divider, Grid, Slider, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material';
import { Link, useSearchParams } from 'react-router-dom';
import { useFeed } from '../../hooks/useFeed';
import { isOfflineReplay } from '../../api/offlineMode';
import { PARTS, componentState, formatValue, latestDvr, numeric } from '../../features/telemetry/channels';
import ExplodedGasTurbineViewer from './ExplodedGasTurbineViewer';

const links = [
  ['DVR','/dvr'],['PdM / RUL','/pdm'],['RTO','/real-time-op'],['Graphs','/graph-analysis'],
  ['Alarms','/alarms'],['Control status','/control'],['Thermovision','/thermo-vision'],
  ['Data loggers','/data-loggers'],['Connection','/connection'],['Databases','/databases'],
  ['CSM','/csm'],['Reporting','/reporting'],['Checklist','/checklist'],['Model performance','/model-performance'],
];
export default function DigitalTwinExplodedPanel({compact=false}) {
  const [params,setParams]=useSearchParams();
  const selected=PARTS.find(p=>p.id===params.get('component'))?.id||'compressor';
  const select=id=>{if(PARTS.some(p=>p.id===id))setParams(prev=>{const next=new URLSearchParams(prev); next.set('component',id); return next;},{replace:true});};
  const [exploded,setExploded]=useState(0.72);
  const [rotating,setRotating]=useState(false);
  const snap=useFeed('/data/real-time',5000);
  const dv=useFeed('/data/dvr/latest?limit=3',15000);
  const ru=useFeed('/predict/rul',30000);
  const rt=useFeed('/rto/suggestion',15000);
  const eff=useFeed('/rto/efficiency_history',30000);
  const raw=snap.data?.status==='available'?snap.data.signals||{}:{};
  const latest=latestDvr(dv.data);
  const validated=latest&&(isOfflineReplay()||Date.now()-Date.parse(latest._time)<120000)?latest:null;
  const rul=ru.data;
  const states=useMemo(()=>Object.fromEntries(PARTS.map(p=>[p.id,{status:componentState(p,validated,rul)}])),[validated,rul]);
  const part=PARTS.find(p=>p.id===selected);
  const color=state=>state==='normal'||state==='connected'?'success':state==='critical'?'error':state==='warning'?'warning':'default';
  const efficiency=Array.isArray(eff.data)&&eff.data.length?eff.data[eff.data.length-1]?.efficiency:null;
  return <Card sx={{width:'100%',overflow:'hidden',color:'#e8f0f6',background:'linear-gradient(145deg,#101f2d,#09131d)',border:'1px solid #29465c',borderRadius:3}}>
    <CardContent sx={{p:compact?2:3}}>
      <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems="center" spacing={1} sx={{mb:2}}>
        <Box><Typography variant={compact?'h6':'h5'} fontWeight={800}>SGT400 | Exploded digital twin</Typography><Typography variant="caption" color="#91a9bc">Interactive assembly, dataset replay, and component evidence.</Typography></Box>
        <Button component={Link} to={'/3d-analysis?component='+selected} variant="outlined">Full 3D view</Button>
      </Stack>
      <Grid container spacing={2}>
        <Grid size={{xs:12,lg:8}}><ExplodedGasTurbineViewer componentStates={states} selectedComponent={selected} onComponentSelect={select} exploded={exploded} rotating={rotating} height={compact?350:520}/>
          <Stack direction="row" alignItems="center" spacing={2}><Typography variant="caption">Exploded view</Typography><Slider min={0} max={1} step={0.01} value={exploded} onChange={(_,v)=>setExploded(v)} aria-label="Exploded view amount"/><Typography>{Math.round(exploded*100)}%</Typography></Stack><Button size="small" onClick={()=>setRotating(v=>!v)}>{rotating?"Stop":"Start"} rotor illustration</Button><Typography variant="caption" display="block">Illustrative animation; actual shaft RPM is not available.</Typography>
        </Grid>
        <Grid size={{xs:12,lg:4}}><Card variant="outlined" sx={{height:'100%',background:'#0b1925',color:'#e8f0f6'}}><CardContent>
          <Typography variant="h6">{part.label}</Typography><Chip label={states[selected]?.status||'unknown'} color={color(states[selected]?.status)} sx={{my:1}}/>
          <Typography variant="caption" display="block">Raw snapshot: {snap.data?.timestamp?new Date(snap.data.timestamp).toLocaleString():'Unavailable'}</Typography>
          {part.signals.length?part.signals.map(field=><Stack key={field} direction="row" justifyContent="space-between" spacing={1} sx={{mt:0.7}}><Typography variant="caption">{field}</Typography><Typography variant="caption" fontWeight={700}>{formatValue(raw[field],field)}</Typography></Stack>):<Alert severity="info" sx={{mt:1}}>No independent sensor mapping for this assembly.</Alert>}
          <Divider sx={{my:2}}/><Typography variant="subtitle2">Connected modules</Typography>
          {[
            [isOfflineReplay()?'DVR rules (offline)':'DVR',dv.status,validated?formatValue(validated.all_rules_pass):'No recent validated record','/dvr'],
            ['PdM / RUL',ru.status,numeric(rul?.rul_value)?rul.rul_value.toFixed(2):numeric(rul?.benchmark_predicted_rul)?'FD001 benchmark: '+rul.benchmark_predicted_rul.toFixed(2)+' cycles (not SGT400)':'Unavailable','/pdm'],
            [isOfflineReplay()?'RTO evidence (offline)':'RTO advisory',rt.status,rt.data?.suggestion_text||'Unavailable','/real-time-op'],
            ['Recorded efficiency',eff.status,numeric(efficiency)?efficiency.toFixed(2)+'%':'Unavailable','/real-time-op'],
          ].map(([name,status,value,path])=><Box key={name} sx={{my:1,p:1,border:'1px solid #203c50',borderRadius:1}}>
            <Stack direction="row" justifyContent="space-between" spacing={1}><Button size="small" component={Link} to={path+'?component='+selected}>{name}</Button><Chip size="small" label={status} color={color(status)}/></Stack><Typography variant="caption" sx={{overflowWrap:'anywhere'}}>{value}</Typography>
          </Box>)}
        </CardContent></Card></Grid>
      </Grid>
      <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" sx={{mt:2}}>{PARTS.map(p=><Chip key={p.id} clickable onClick={()=>select(p.id)} label={p.label} variant={p.id===selected?'filled':'outlined'} color={p.id===selected?'primary':'default'}/>)}</Stack>
      {!compact&&<TableContainer sx={{mt:2}}><Table size="small" aria-label="SGT400 assembly telemetry mapping"><TableHead><TableRow>{['Assembly','Mapped channels','Temperature','Component evidence'].map(h=><TableCell key={h} sx={{color:'#bcd0df'}}>{h}</TableCell>)}</TableRow></TableHead><TableBody>{PARTS.map(p=><TableRow key={p.id} hover selected={p.id===selected} onClick={()=>select(p.id)} sx={{cursor:'pointer'}}><TableCell sx={{color:'#e8f0f6'}}><Button onClick={()=>select(p.id)} size="small">{p.label}</Button></TableCell><TableCell sx={{color:'#e8f0f6'}}>{p.signals.join(', ')||'Not mapped'}</TableCell><TableCell sx={{color:'#e8f0f6'}}>{p.signals.filter(k=>k.startsWith('Temperature_')).map(k=>formatValue(raw[k],k)+(numeric(raw[k])?' °C':'')).join(' / ')||'Unavailable'}</TableCell><TableCell><Chip size="small" label={states[p.id]?.status||'unknown'} color={color(states[p.id]?.status)}/></TableCell></TableRow>)}</TableBody></Table></TableContainer>}
      {!compact&&<Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" sx={{mt:2}}>{links.map(([name,path])=><Button key={path} size="small" variant="outlined" component={Link} to={path+'?component='+selected}>{name}</Button>)}</Stack>}
      <Alert severity="info" sx={{mt:2}}>Actual stored replay data, not live field telemetry. In offline mode, validation and model evidence are historical records independent of the currently replayed row. Global compressor measurements are not relabeled as turbine-stage or thermal camera measurements. Model output and advisories are not industrial commands.</Alert>
    </CardContent>
  </Card>;
}
