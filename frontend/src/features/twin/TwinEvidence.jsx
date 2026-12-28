import React from 'react';
import {Box, Paper, Typography, Button, Chip, Stack, Alert, Table, TableBody, TableRow, TableCell} from '@mui/material';
import {Link as RouterLink} from 'react-router-dom';
import {simulationComponent,channelLabel,reading} from './ComponentTelemetryTable';
import {componentById, MODULES, modulePath, TAGS, SYSTEM_TAGS, asNumber, dvrState, rtoState, timestampOf} from './turbineCatalog';

const displayTime = row => timestampOf(row) ? new Date(timestampOf(row)).toLocaleString() : '—';
const format = v => asNumber(v)===null?'—':asNumber(v).toLocaleString(undefined,{maximumFractionDigits:3});
const cardSx={p:2,border:'1px solid #354b59',borderRadius:2,backgroundColor:'#132330',height:'100%'};
function Title({children,status}) {
  return <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1} sx={{mb:1}}>
    <Typography fontWeight={700}>{children}</Typography><Chip size="small" label={status} variant="outlined" sx={{color:'#b4d1e3',borderColor:'#527385',maxWidth:'70%'}}/>
  </Stack>;
}
export function SensorTable({component, data}) {
  const tags = component ? component.tags : SYSTEM_TAGS;
  return tags.length ? <Table size="small" aria-label="Mapped sensor channels"><TableBody>{tags.map(tag=><TableRow key={tag}>
    <TableCell sx={{py:.7}}><Typography variant="body2">{TAGS[tag][0]}</Typography><Typography variant="caption" color="text.secondary">{tag}</Typography></TableCell>
    <TableCell align="right" sx={{py:.7,whiteSpace:'nowrap'}}>{format(data?.[tag])} {asNumber(data?.[tag])!==null?TAGS[tag][1]:''}</TableCell>
  </TableRow>)}</TableBody></Table> : <Typography variant="body2" color="text.secondary">No related data channel is configured. A plant tag dictionary is required.</Typography>;
}
export function TwinEvidence({data, selected, only}) {
  const part = componentById(selected);
  const {dvr,rul,rto,pdm=rul,dvrFresh,rulFresh,rtoFresh} = data;
  const demo = data.mode === "demo";
  const telemetry = simulationComponent(data,selected);
  const status = (record, operational) => demo && record.data ? "Example fixture" : operational;
  const recs=Array.isArray(pdm.data?.recommendations)?pdm.data.recommendations:[];
  const visible = id => !only || only===id;
  return <Box>
    <Alert severity="info" sx={{mb:2}}>{demo
      ? 'Demo · live component simulation and fixed analytical examples, read-only. Not plant measurements, predictions or operating instructions. Missing data remains unavailable.'
      : 'Read-only evidence from the existing compressor pipeline. Physical SGT-400 provenance is unverified. No control commands are sent.'}</Alert>
    {demo&&telemetry&&only&&only!=='dvr'&&<Alert severity="info" sx={{mb:2}}>{part.name} · live simulation · temperature {reading(telemetry.channels.temperature)} · health index {telemetry.simulation_health}% (simulated, not a component prediction).</Alert>}
    <Box sx={{display:'grid',gridTemplateColumns:only?'1fr':{xs:'1fr',sm:'repeat(2,minmax(0,1fr))'},gap:1.5}}>
      {visible('dvr')&&<Paper sx={cardSx}>
        <Title status={status(dvr,dvr.data?dvrState(dvr.data):dvr.status)}>DVR · data quality</Title>
        <Typography variant="caption" color="text.secondary">{demo?"Sample record":"Validated sensor stream"} · {displayTime(dvr.data)}</Typography>
        {!demo&&dvr.data&&!dvrFresh&&<Typography color="warning.main" variant="body2">Historical value — not current telemetry.</Typography>}
        {demo&&part ? (telemetry ? <Table size="small" aria-label="Simulated component channels"><TableBody>{Object.entries(telemetry.channels).map(([name,channel])=><TableRow key={name}><TableCell>{channelLabel(name)} · simulation</TableCell><TableCell align="right">{reading(channel)}</TableCell></TableRow>)}</TableBody></Table> : <Typography color="text.secondary">Component simulation unavailable.</Typography>) : <SensorTable component={part} data={dvr.data}/>}
        <Typography variant="caption" color="text.secondary" sx={{display:'block',mt:1}}>Correction: {dvr.data?.Data_Corrected===true?'applied':dvr.data?.Data_Corrected===false?'not applied':'unknown'} · Record-level quality; mapped channels are generic inlet/outlet observations, not stage-mounted sensors or a component health score.</Typography>
        {!only&&<Button component={RouterLink} to={modulePath('dvr',selected)} size="small" sx={{mt:1}}>Open DVR</Button>}
      </Paper>}
      {visible('rul')&&<Paper sx={cardSx}>
        <Title status={status(rul,rul.data?(rulFresh?'Received':'Stale'):rul.status)}>RUL · system prediction</Title>
        <Typography variant="h4" fontWeight={700}>{format(rul.data?.rul_value)}{rul.data?' days':''}</Typography>
        <Typography variant="body2" color="text.secondary">Model-reported units · {displayTime(rul.data)}</Typography>
        <Typography variant="caption" color="text.secondary" sx={{display:'block',mt:1}}>The endpoint returns one system estimate, not remaining life for {part?.name||'individual parts'}. No confidence interval is supplied.</Typography>
        {!only&&<Button component={RouterLink} to={modulePath('rul',selected)} size="small" sx={{mt:1}}>Open RUL</Button>}
      </Paper>}
      {visible('real-time-op')&&<Paper sx={cardSx}>
        <Title status={status(rto,rto.data?rtoState(rto.data):rto.status)}>RTO · advisory</Title>
        <Typography variant="body2">{rto.data?.suggestion_text||'Awaiting an optimization suggestion from the existing RTO stream.'}</Typography>
        <Typography variant="caption" color="text.secondary" sx={{display:'block',mt:1}}>Generated: {displayTime(rto.data)}</Typography>
        {rtoFresh&&rto.data?.validated===true&&rto.data?.validation_status==='validated'&&asNumber(rto.data?.action_value)!==null&&<Typography variant="body2" sx={{mt:1}}>Proposed load factor: {format(rto.data.action_value*100)}% · advisory only</Typography>}
        <Typography variant="caption" color="text.secondary">System-level suggestion; never an approval to operate equipment.</Typography>
        {!only&&<Button component={RouterLink} to={modulePath('real-time-op',selected)} size="small" sx={{mt:1}}>Open RTO</Button>}
      </Paper>}
      {visible('pdm')&&<Paper sx={cardSx}>
        <Title status={status(pdm,pdm.data?(rulFresh?'Received':'Stale'):pdm.status)}>PdM · recommendations</Title>
        {recs.length?recs.map((rec,i)=><Box key={rec.id??i} sx={{borderBottom:'1px solid #314653',py:1}}><Typography fontWeight={600} variant="body2">{rec.component||'System'}</Typography><Typography variant="body2">{rec.action}</Typography><Typography variant="caption" color="text.secondary">{rec.urgency||'Unknown urgency'}</Typography></Box>):<Typography variant="body2" color="text.secondary">No maintenance recommendations received.</Typography>}
        <Typography variant="caption" color="text.secondary">{demo?"Example recommendation, not a maintenance instruction.":"Rule-generated from the system estimate; not a verified SGT-400 work order."} {part?'Selection does not imply component attribution.':''}</Typography>
        {!only&&<Button component={RouterLink} to={modulePath('pdm',selected)} size="small" sx={{mt:1}}>Open PdM</Button>}
      </Paper>}
    </Box>
  </Box>;
}
export function ModuleNavigation({selected}) {
  return <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">{MODULES.map(m=><Button key={m.id} variant="outlined" size="small" component={RouterLink} to={modulePath(m.id,selected)}>{m.name}</Button>)}</Stack>;
}
