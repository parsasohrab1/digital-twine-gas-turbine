import React, {useState, useEffect} from 'react';
import {Box, Paper, Typography, Select, MenuItem, FormControl, InputLabel, Button, Chip, Stack, Switch, FormControlLabel, Slider, Table, TableBody, TableCell, TableHead, TableRow, TableContainer} from '@mui/material';
import {useSearchParams} from 'react-router-dom';
import PageHeader from '../components/common/PageHeader';
import GasTurbineViewer from '../components/3d/GasTurbineViewer';
import {COMPONENTS, componentById, validComponent, TAGS, asNumber} from '../features/twin/turbineCatalog';
import {useTwinData} from '../features/twin/useTwinData';
import {TwinEvidence, ModuleNavigation} from '../features/twin/TwinEvidence';

const surface={background:'#132330',border:'1px solid #354b59',borderRadius:2};
export default function ThreeDAnalysis() {
  const [params,setParams] = useSearchParams();
  const id=params.get('component');
  const [selected,setSelected] = useState(validComponent(id)?id:null);
  useEffect(()=>{setSelected(validComponent(id)?id:null);},[id]);
  const part=componentById(selected);
  const [viewMode,setViewMode]=useState('exploded'), [focus,setFocus]=useState('all'), [explosion,setExplosion]=useState(.65);
  const [heatMap,setHeatMap]=useState(false), [labels,setLabels]=useState(true), [resetKey,setResetKey]=useState(0);
  const data=useTwinData();
  const heatAvailable=data.dvrFresh && data.dvr.data?.all_rules_pass===true;
  const choose=next=>{if(!validComponent(next))return; setSelected(next); const p=new URLSearchParams(params);p.set('component',next);setParams(p,{replace:true}); const target=componentById(next);if(focus!=='all'&&focus!==next&&focus!==target.group)setFocus('all');};
  const reset=()=>{setSelected(null);setViewMode('exploded');setFocus('all');setExplosion(.65);setHeatMap(false);setLabels(true);setResetKey(k=>k+1);setParams({},{replace:true});};
  return <Box>
    <PageHeader title="3D Analysis Operations" subtitle="SGT-400 · Interactive exploded assembly and shared DVR, RUL, RTO and PdM evidence."/>
    <Stack direction="row" spacing={1} sx={{mb:2}} useFlexGap flexWrap="wrap">
      <Chip label="Schematic / non-OEM" color="info" variant="outlined"/><Chip label="Read-only · no control writes" variant="outlined"/><Chip label={data.dvrFresh?'DVR record received':'No fresh DVR data'} color={data.dvrFresh?'success':'default'} variant="outlined"/>
    </Stack>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',lg:'minmax(0,2.25fr) minmax(250px,1fr)'},gap:2,mb:2}}>
      <Paper sx={{...surface,overflow:'hidden',height:{xs:470,lg:500}}}>
        <GasTurbineViewer onComponentSelect={choose} selectedComponent={selected} viewMode={viewMode} explosion={explosion} componentFocus={focus} showHeatMap={heatMap&&heatAvailable} showLabels={labels} dvr={data.dvr.data} resetKey={resetKey}/>
      </Paper>
      <Paper sx={{...surface,p:2,display:'flex',flexDirection:'column',gap:2}}>
        <Typography variant="h6" fontWeight={700}>3D Controls</Typography>
        <FormControl fullWidth size="small"><InputLabel id="view-mode-label">View Mode</InputLabel>
          <Select labelId="view-mode-label" label="View Mode" value={viewMode} onChange={e=>setViewMode(e.target.value)}>
            <MenuItem value="exploded">Exploded View</MenuItem><MenuItem value="cutaway">Cutaway View</MenuItem><MenuItem value="full">Assembled (transparent casing)</MenuItem><MenuItem value="wireframe">Wireframe</MenuItem><MenuItem value="solid">Solid</MenuItem>
          </Select>
        </FormControl>
        <Box><Typography variant="body2">Separation {Math.round(explosion*100)}%</Typography><Slider aria-label="Exploded separation" value={explosion} onChange={(_,v)=>setExplosion(v)} min={0} max={1} step={.05} disabled={viewMode!=='exploded'}/></Box>
        <FormControl fullWidth size="small"><InputLabel id="component-focus-label">Component Focus</InputLabel><Select labelId="component-focus-label" label="Component Focus" value={focus} onChange={e=>setFocus(e.target.value)}><MenuItem value="all">All Components</MenuItem>{COMPONENTS.map(c=><MenuItem value={c.id} key={c.id}>{c.name}</MenuItem>)}</Select></FormControl>
        <FormControlLabel control={<Switch checked={heatMap} onChange={e=>setHeatMap(e.target.checked)}/>} label="Temperature channel overlay"/>
        {heatMap&&heatAvailable&&<Typography variant="caption" color="text.secondary">Cool → warm: illustrative channel color scale (0–1000 °C), not an alarm threshold.</Typography>}
        {heatMap&&!heatAvailable&&<Typography variant="caption" color="warning.main">No fresh temperature channel with passed DVR rules. Neutral geometry retained.</Typography>}
        <FormControlLabel control={<Switch checked={labels} onChange={e=>setLabels(e.target.checked)}/>} label="Component Labels"/>
        <Button variant="outlined" onClick={reset}>Reset assembly</Button>
        <Box sx={{borderTop:'1px solid #354b59',pt:1}}>
          <Typography variant="caption" color="text.secondary">SELECTED COMPONENT</Typography>
          <Typography fontWeight={700}>{part?.name||'Select a part'}</Typography>
          <Typography variant="body2" color="text.secondary">{part?.tags.length?part.tags.map(tag=>TAGS[tag][0]).join(' · '):part?'No dedicated sensor mapping':'Pick a mesh, label, or table row.'}</Typography>
        </Box>
        <ModuleNavigation selected={selected}/>
      </Paper>
    </Box>
    <Paper sx={{...surface,p:2,mb:2}}>
      <Typography variant="h6" fontWeight={700} sx={{mb:1}}>Component Status · sensor mapping</Typography>
      <TableContainer><Table size="small"><TableHead><TableRow><TableCell>Assembly</TableCell><TableCell>Mapped channels</TableCell><TableCell>Temperature</TableCell><TableCell>Component health</TableCell></TableRow></TableHead>
        <TableBody>{COMPONENTS.map(c=>{const t=c.tags.find(tag=>tag.startsWith('Temperature')), v=t?asNumber(data.dvr.data?.[t]):null;return <TableRow key={c.id} hover selected={selected===c.id} sx={{cursor:'pointer'}} onClick={()=>choose(c.id)}>
          <TableCell><Button size="small" color="inherit" onClick={e=>{e.stopPropagation();choose(c.id);}}>{c.name}</Button></TableCell>
          <TableCell>{c.tags.join(', ')||'Not mapped'}</TableCell><TableCell>{v===null?'—':v.toFixed(1)+' °C'+(data.dvrFresh?'':' (stale)')}</TableCell><TableCell>Not available</TableCell>
        </TableRow>;})}</TableBody></Table></TableContainer>
    </Paper>
    <Typography variant="h6" fontWeight={700} sx={{mb:1}}>Connected modules · {part?.name||'System overview'}</Typography>
    <TwinEvidence data={data} selected={selected}/>
  </Box>;
}
