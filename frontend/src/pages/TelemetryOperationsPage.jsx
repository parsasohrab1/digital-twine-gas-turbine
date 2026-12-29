import React, { useMemo, useState } from 'react';
import { Alert, Box, Button, Chip, Divider, MenuItem, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography } from '@mui/material';
import { Link, useSearchParams } from 'react-router-dom';
import { useSelector } from 'react-redux';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import PageHeader from '../components/common/PageHeader';
import ModelPerformancePanel from '../components/common/ModelPerformancePanel';
import { useFeed } from '../hooks/useFeed';
import { isOfflineReplay } from '../api/offlineMode';
import { PARTS, SIGNALS, formatValue, latestDvr, numeric, componentState } from '../features/telemetry/channels';

const MODES = {
  dvr:'DVR | Data validation', graph:'Graph Analysis', rto:'Real Time Optimization', pdm:'PdM | RUL and condition',
  alarms:'Alarm Systems', connection:'Connection | service health', loggers:'Data Loggers', csm:'Compressor Condition & System Monitoring',
  thermo:'Thermovision Monitoring', control:'System Control | read-only', reporting:'System Reporting', databases:'Database status', charts:'Live chart diagnostics'
};
const opModes = ['alarms','connection','loggers','csm','reporting','databases'];
const seriesModes = ['graph','loggers','thermo','charts'];
const signalModes = ['dvr','graph','rto','pdm','thermo','control','reporting'];
const surface = {p:2,border:'1px solid',borderColor:'divider',borderRadius:2,minWidth:0};
const label = field => field.replace(/_/g,' ');
const statusColor = value => value==='up'||value==='connected'||value==='normal'?'success':value==='critical'||value==='down'?'error':value==='warning'?'warning':'default';

function Panel({title,children}) {return <Paper variant="outlined" sx={surface}><Typography variant="h6" sx={{mb:1.5}}>{title}</Typography>{children}</Paper>;}
function Rows({entries,fieldHeading='Channel',valueHeading='Value'}) {
  return <TableContainer><Table size="small"><TableHead><TableRow><TableCell>{fieldHeading}</TableCell><TableCell align="right">{valueHeading}</TableCell></TableRow></TableHead><TableBody>
    {entries.length?entries.map(([key,value])=><TableRow key={key}><TableCell>{label(key)}</TableCell><TableCell align="right">{formatValue(value,key)}</TableCell></TableRow>):<TableRow><TableCell colSpan={2}>No data available</TableCell></TableRow>}
  </TableBody></Table></TableContainer>;
}
function FeedStatus({feed}) {return <Chip size="small" label={feed.status} color={statusColor(feed.status)}/>;}
function Trend({records,field}) {
  const rows=Array.isArray(records)?records.filter(x=>numeric(x.value)&&Number.isFinite(Date.parse(x.time))):[];
  return <Box sx={{height:285,minWidth:0}}>{rows.length?<ResponsiveContainer width="100%" height="100%"><LineChart data={rows}>
    <CartesianGrid strokeDasharray="3 3" opacity={0.25}/><XAxis dataKey="time" tickFormatter={v=>new Date(v).toLocaleTimeString()} minTickGap={28}/>
    <YAxis domain={['auto','auto']}/><Tooltip labelFormatter={v=>new Date(v).toLocaleString()}/><Line type="monotone" dataKey="value" name={label(field)} stroke="#36b9a8" dot={false} connectNulls={false} isAnimationActive={false}/>
  </LineChart></ResponsiveContainer>:<Alert severity="info">No samples available for this channel. No values have been substituted.</Alert>}</Box>;
}
function exportCsv(records,field) {
  const safeField=String(field).replace(/[^a-zA-Z0-9_]/g,'');
  const rows=(Array.isArray(records)?records:[]).filter(r=>numeric(r.value)&&Number.isFinite(Date.parse(r.time)));
  if(!rows.length)return;
  const csv='time,field,value,source\n'+rows.map(r=>new Date(r.time).toISOString()+','+safeField+','+r.value+','+(isOfflineReplay()?'offline_master_dataset_replay':'influxdb_replay')).join('\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'})); const a=document.createElement('a');
  a.href=url;a.download='sgt400-'+safeField+'.csv';a.click();URL.revokeObjectURL(url);
}
export default function TelemetryOperationsPage({mode='graph'}) {
  const auth=useSelector(s=>s.auth?.isAuthenticated);
  const [params,setParams]=useSearchParams();
  const selected=PARTS.find(p=>p.id===params.get('component'))?.id||(mode==='pdm'?'bearings':mode==='thermo'?'inlet':'compressor');
  const setSelected=id=>setParams(prev=>{const next=new URLSearchParams(prev);next.set('component',id);return next;},{replace:true});
  const [field,setField]=useState(mode==='thermo'?'Temperature_In':'Pressure_In');
  const [alarmFilter,setAlarmFilter]=useState('');
  const part=PARTS.find(x=>x.id===selected)||PARTS[1];
  const snap=useFeed(signalModes.includes(mode)?'/data/real-time':null,5000);
  const dvr=useFeed(['dvr','pdm','reporting'].includes(mode)?'/data/dvr/latest?limit=3':null,15000);
  const rul=useFeed(['pdm','reporting'].includes(mode)?'/predict/rul':null,30000);
  const suggestion=useFeed(mode==='rto'?'/rto/suggestion':null,15000);
  const history=useFeed(mode==='rto'?'/rto/efficiency_history':null,30000);
  const operations=useFeed(opModes.includes(mode)?'/data/operations':null,30000);
  const series=useFeed(seriesModes.includes(mode)?'/data/series?field='+encodeURIComponent(field):null,15000);
  const vibration=useFeed(mode==='pdm'?'/predict/predict_vibration':null,60000);
  const control=useFeed(mode==='control'&&auth?'/control/status':null,30000);
  const source=snap.data?.status==='available'?snap.data.signals||{}:{};
  const newest=latestDvr(dvr.data);
  const validated=newest && (isOfflineReplay() || Date.now()-Date.parse(newest._time)<120000) ? newest : null;
  const signals=mode==='thermo'?part.signals.filter(k=>k.startsWith('Temperature_')):part.signals;
  const currentState=componentState(part,validated,rul.data);
  const alarms=useMemo(()=>Array.isArray(operations.data?.alarms)?operations.data.alarms.filter(a=>JSON.stringify(a).toLowerCase().includes(alarmFilter.toLowerCase())):[],[operations.data,alarmFilter]);
  const fieldOptions=mode==='thermo'?['Temperature_In','Temperature_Out','Ambient_Temperature']:SIGNALS;
  const serviceEntries=Object.entries(operations.data?.services||{});
  const safeRul=numeric(rul.data?.rul_value)?rul.data.rul_value:null;
  const refreshAll=()=>{[snap,dvr,rul,suggestion,history,operations,series,vibration,control].forEach(f=>f.refresh());};
  return <Box sx={{width:'100%',minWidth:0}}>
    <PageHeader title={MODES[mode]||MODES.graph} subtitle={isOfflineReplay()?"SGT400 | Offline replay and historical benchmark evidence":"SGT400 | Dataset replay and directly queried runtime evidence"}/>
    <Alert severity="info" sx={{mb:2}}>Telemetry is actual stored project dataset replay, not live plant instrumentation. Unmapped channels are unavailable. Advisory results are not control commands.</Alert>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1.5} alignItems={{xs:'stretch',sm:'center'}} sx={{mb:2}}>
      <TextField select size="small" label="SGT400 assembly" value={selected} onChange={e=>setSelected(e.target.value)} sx={{minWidth:220}}>
        {PARTS.map(p=><MenuItem key={p.id} value={p.id}>{p.label}</MenuItem>)}
      </TextField>
      <Button component={Link} to={'/3d-analysis?component='+encodeURIComponent(selected)} variant="outlined">Inspect in 3D</Button>
      <Button onClick={refreshAll} variant="outlined">Refresh data</Button>
      {signalModes.includes(mode)&&<FeedStatus feed={snap}/>}
      {opModes.includes(mode)&&<FeedStatus feed={operations}/>}
    </Stack>
    <Stack spacing={2}>
      {signalModes.includes(mode)&&<Panel title={'SGT400 assembly | '+part.label}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{mb:1}}><Chip label={'Component evidence: '+currentState} color={statusColor(currentState)}/><Typography variant="caption">Replay timestamp: {snap.data?.timestamp?new Date(snap.data.timestamp).toLocaleString():'Unavailable'}</Typography></Stack>
        {mode==='thermo'&&<Alert severity="warning">These are compressor/inlet temperature channels, not thermal images or individual turbine-stage temperatures. No thermal camera feed is configured.</Alert>}
        {signals.length?<Rows entries={signals.map(k=>[k,source[k]])}/>:<Alert severity="warning">No independently mapped sensor channels for this assembly.</Alert>}
      </Panel>}
      {seriesModes.includes(mode)&&<Panel title="Recorded sensor trends">
        <Stack direction="row" spacing={1} alignItems="center" sx={{mb:1}}><TextField size="small" select label="Sensor channel" value={field} onChange={e=>setField(e.target.value)} sx={{minWidth:210}}>{fieldOptions.map(k=><MenuItem key={k} value={k}>{label(k)}</MenuItem>)}</TextField><FeedStatus feed={series}/><Button disabled={!series.data?.records?.length} onClick={()=>exportCsv(series.data?.records,field)}>Export CSV</Button></Stack>
        <Trend records={series.data?.records} field={field}/>
      </Panel>}
      {mode==='dvr'&&<Panel title={isOfflineReplay()?"Offline DVR rule checks":"Persisted DVR validation"}>
        <FeedStatus feed={dvr}/><Typography variant="caption" sx={{display:'block',mt:1}}>{isOfflineReplay()?'Rule check playback time:':'Validated timestamp:'} {validated?new Date(validated._time).toLocaleString():'Unavailable'}</Typography>
        <Rows entries={['all_rules_pass','rule_violation_flag',...(isOfflineReplay()?[]:['Data_Quality_Score','PCA_Available','Reconstruction_Error','Gross_Error','Grubbs_Available','Grubbs_Outlier','Data_Corrected']),...Object.keys(validated||{}).filter(k=>k.startsWith('rule_')&&k!=='rule_violation_flag')].map(k=>[k,validated?.[k]])}/>
        <Divider sx={{my:1}}/><Typography variant="subtitle1">{isOfflineReplay()?'Replay channels for selected assembly (rule checks only)':'Validated channels for selected assembly'}</Typography><Rows entries={part.signals.map(k=>[k,validated?.[k]])}/>
      </Panel>}
      {mode==='rto'&&<>
        <Panel title={isOfflineReplay()?"Offline RTO validation evidence":"Persisted RTO advisory"}><FeedStatus feed={suggestion}/><Alert severity="info" sx={{mt:1}}>{suggestion.data?.suggestion_text||'No advisory available.'}</Alert><Typography variant="caption">{suggestion.data?.generated_at?new Date(suggestion.data.generated_at).toLocaleString():'No timestamp'} — no execution permitted in this deployment.</Typography></Panel>
        <Panel title="Recorded efficiency history (%)"><FeedStatus feed={history}/><Trend field="Efficiency (%)" records={Array.isArray(history.data)?history.data.map(row=>({time:row.time,value:row.efficiency})):[]}/></Panel>
        <Panel title="Observed operating channels"><Rows entries={['Load_Factor','Efficiency','Power_Consumption','Fuel_Quality','Air_Pollution'].map(k=>[k,source[k]])}/><Typography variant="caption">Fuel consumption and quantified plant emissions are unavailable unless separately measured.</Typography></Panel>
      </>}
      {['pdm','reporting'].includes(mode)&&<Panel title={isOfflineReplay()&&numeric(rul.data?.benchmark_predicted_rul)?"NASA C-MAPSS FD001 holdout benchmark (not SGT400)":"Stored RUL prediction and recommendations"}>
        <FeedStatus feed={rul}/><Typography variant="h4" sx={{mt:1}}>{safeRul===null?(numeric(rul.data?.benchmark_predicted_rul)?rul.data.benchmark_predicted_rul.toFixed(2)+' cycles':'Unavailable'):safeRul.toFixed(2)}</Typography>
        <Typography variant="caption">{numeric(rul.data?.benchmark_predicted_rul)?'Benchmark unit '+rul.data.benchmark_unit+'; actual '+rul.data.benchmark_actual_rul+' cycles. Not a SGT400 prognosis.':'Reported RUL value (project model output; not a certified remaining-life estimate).'} {rul.data?.prediction_time||''}</Typography>
        {Array.isArray(rul.data?.recommendations)&&rul.data.recommendations.length?rul.data.recommendations.map((rec,i)=><Alert key={rec.id??i} severity={rec.urgency==='High'?'warning':'info'} sx={{mt:1}}>{rec.component}: {rec.action}</Alert>):<Alert severity="info" sx={{mt:1}}>{numeric(rul.data?.benchmark_predicted_rul)?'Benchmark only; no equipment maintenance recommendation.':'No persisted recommendation available.'}</Alert>}
        {mode==='pdm'&&<><Typography variant="subtitle1" sx={{mt:2}}>{isOfflineReplay()?'Recorded vibration prediction evidence':'Vibration prediction'}</Typography><FeedStatus feed={vibration}/>{Array.isArray(vibration.data)&&vibration.data.length?<Rows entries={Object.entries(vibration.data[0]).filter(([,v])=>typeof v!=='object')}/>:<Typography>No vibration forecast available.</Typography>}</>}
      </Panel>}
      {mode==='alarms'&&<Panel title="Persisted alarms | MySQL">
        <TextField fullWidth size="small" label="Filter recorded alerts" value={alarmFilter} onChange={e=>setAlarmFilter(e.target.value)} sx={{mb:1}}/>
        <Typography variant="caption">Stored alarm count: {formatValue(operations.data?.counts?.alarms)} | latest 100 records</Typography>
        <TableContainer sx={{maxHeight:620}}><Table size="small" stickyHeader><TableHead><TableRow>{['Timestamp','Type','Urgency','Details','Acknowledged'].map(x=><TableCell key={x}>{x}</TableCell>)}</TableRow></TableHead><TableBody>
          {alarms.length?alarms.map(a=><TableRow key={a.id}><TableCell>{a.timestamp}</TableCell><TableCell>{a.alert_type}</TableCell><TableCell>{a.urgency||'Unknown'}</TableCell><TableCell>{a.details}</TableCell><TableCell>{a.acknowledged==null?'Unknown':a.acknowledged?'Yes':'No'}</TableCell></TableRow>):<TableRow><TableCell colSpan={5}>{Array.isArray(operations.data?.alarms)?'No matching recorded alerts':'Alert data unavailable'}</TableCell></TableRow>}
        </TableBody></Table></TableContainer>
      </Panel>}
      {['connection','csm','databases','reporting'].includes(mode)&&<Panel title={isOfflineReplay()?"Recorded service observations (historical)":"Runtime service health (direct probes and Prometheus)"}>
        <TableContainer><Table size="small"><TableHead><TableRow><TableCell>Service</TableCell><TableCell>Observed status</TableCell></TableRow></TableHead><TableBody>{serviceEntries.length?serviceEntries.map(([k,v])=><TableRow key={k}><TableCell>{k}</TableCell><TableCell><Chip size="small" label={v} color={statusColor(v)}/></TableCell></TableRow>):<TableRow><TableCell colSpan={2}>Runtime probe data unavailable</TableCell></TableRow>}</TableBody></Table></TableContainer>
        <Typography variant="caption">Probe time: {operations.data?.timestamp?new Date(operations.data.timestamp).toLocaleString():'Unavailable'}</Typography>
      </Panel>}
      {isOfflineReplay()&&operations.data?.offline_stats&&<Panel title="Offline replay process metrics"><Rows entries={Object.entries(operations.data.offline_stats)}/></Panel>}
      {['databases','reporting','loggers','csm'].includes(mode)&&!operations.data?.offline_stats&&<>
        <Panel title="Persisted MySQL record counts"><Rows entries={Object.entries(operations.data?.counts||{})}/></Panel>
        <Panel title="Kafka end offsets (message evidence)"><Rows entries={Object.entries(operations.data?.kafka_offsets||{})}/></Panel>
        <Panel title="Prometheus processing metrics"><Rows entries={Object.entries(operations.data?.metrics||{})}/></Panel>
      </>}
      {mode==='csm'&&<Alert severity="info">Host CPU, memory, disk I/O and network latency are not instrumented by the configured scrape targets; no estimates are displayed.</Alert>}
      {['dvr','pdm','rto','reporting','csm','graph','alarms'].includes(mode)&&<ModelPerformancePanel groups={{dvr:['DVR','RTM'],pdm:['PdM','RUL'],rto:['RTO','KPI'],csm:['RTM'],graph:['KPI','PdM'],alarms:['RTM']}[mode]}/>}
      {mode==='control'&&<Panel title="Industrial control status">
        <Alert severity="warning">Physical writes are disabled in the local replay deployment. No automatic action or emergency-stop command is issued from this view.</Alert>
        {!auth?<Button component={Link} to="/login" sx={{mt:1}}>Optional login for protected status</Button>:<><FeedStatus feed={control}/><Rows entries={Object.entries(control.data?.control_parameters||{})}/></>}
      </Panel>}
    </Stack>
  </Box>;
}
