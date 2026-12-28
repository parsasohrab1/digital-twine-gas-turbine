// Operational evidence is the default. Keep pre-existing illustrative pages
// accessible but explicitly quarantined as examples, not plant observations.
import React, {useState} from 'react';
import {Alert, Box, Button, Chip, Stack, Typography, MenuItem, Select} from '@mui/material';
import {Link as RouterLink,useSearchParams} from 'react-router-dom';
import {COMPONENTS, validComponent, MODULES, modulePath} from '../features/twin/turbineCatalog';
import {TwinEvidence, ModuleNavigation} from '../features/twin/TwinEvidence';
import {useTwinData} from '../features/twin/useTwinData';

export default function TwinModulePage({module, Demo}) {
  const [params,setParams] = useSearchParams(), [showDemo,setShowDemo] = useState(false);
  const id=params.get('component'), selected=validComponent(id)?id:'';
  const name=MODULES.find(m=>m.id===module);
  const data=useTwinData();
  const select=id=>setParams(id?{component:id}:{},{replace:true});
  return <Box>
    <Stack direction="row" justifyContent="space-between" alignItems="center" flexWrap="wrap" gap={1} sx={{mb:2}}>
      <Box><Typography variant="h4">{name.name} · {name.description}</Typography><Typography variant="body2" color="text.secondary">Shared turbine assembly context</Typography></Box>
      <Button variant="outlined" component={RouterLink} to={modulePath('3d-analysis',selected)}>Back to 3D assembly</Button>
    </Stack>
    <Stack direction="row" useFlexGap flexWrap="wrap" alignItems="center" gap={1} sx={{mb:2}}>
      <Select size="small" value={selected} onChange={e=>select(e.target.value)} displayEmpty inputProps={{'aria-label':'Selected component'}}><MenuItem value="">System overview</MenuItem>{COMPONENTS.map(c=><MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}</Select>
      <ModuleNavigation selected={selected}/>
    </Stack>
    <TwinEvidence data={data} selected={selected} only={module}/>
    {Demo&&<Box sx={{mt:3}}>
      <Button variant="outlined" onClick={()=>setShowDemo(v=>!v)}>{showDemo?'Hide':'Show'} legacy simulation charts</Button>
      {showDemo&&<Box sx={{mt:2}}><Alert severity="warning" sx={{mb:2}}>Legacy demonstration only. Example values, charts and schedules below are synthetic and must not be used for maintenance or operating decisions.</Alert><Demo/></Box>}
    </Box>}
  </Box>;
}
