import React from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Chip, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import evidence from '../../features/telemetry/modelPerformance.json';

const finite = x => typeof x === 'number' && Number.isFinite(x);
const fmt = x => finite(x) ? Number(x.toPrecision(5)).toLocaleString('en-US',{maximumSignificantDigits:5}) : 'Unavailable';
const pct = x => finite(x) ? x.toFixed(2)+'%' : 'Unavailable';
const metricLabels = {r2:'R²', mae:'MAE', rmse:'RMSE', wape_pct:'WAPE (%)', balanced_accuracy:'Balanced accuracy (fraction)', anomaly_precision:'Precision (fraction)', anomaly_recall:'Recall (fraction)', anomaly_f1:'F1 (fraction)', roc_auc_anomaly:'ROC-AUC', pr_auc_anomaly:'PR-AUC', accuracy_within_10pct:'Within 10% (%)', accuracy_within_20pct:'Within 20% (%)', mean_reward_per_step:'Mean reward / step', predicted_violations:'Predicted violations', e_stops:'Simulated E-stops', phm_asymmetric_score:'PHM score', mase:'MASE', rmsse:'RMSSE'};
const metricText = (key,value) => (metricLabels[key]||key)+': '+fmt(value);

export default function ModelPerformancePanel({groups}) {
  const show = row => !groups || groups.includes(row.group);
  const models = evidence.models.filter(show);
  const candidates = evidence.candidates.filter(show);
  return <Paper variant="outlined" sx={{p:2,mt:2,borderColor:'divider',minWidth:0}} id="model-performance">
    <Typography variant="h5" sx={{mb:1}}>Model accuracy &amp; algorithm optimization</Typography>
    <Alert severity="info" sx={{mb:2}}>Offline evaluation reports, not live model accuracy. Regression R² is not classification accuracy; gains refer only to the stated benchmark baseline. Dataset, split and model identity are retained. No SGT400 field-performance certification is implied.</Alert>
    <TableContainer><Table size="small" aria-label="Model accuracy and optimization"><TableHead><TableRow>
      {['Subsystem / target','Evaluated algorithm','Accuracy / tolerance','Optimization gain','Evaluation metrics','Provenance'].map(x=><TableCell key={x}>{x}</TableCell>)}
    </TableRow></TableHead><TableBody>
      {models.map(row=><TableRow key={row.group+row.target+row.model}>
        <TableCell><Typography fontWeight={600}>{row.group}</Typography>{row.target}</TableCell>
        <TableCell>{row.model.replace(/_/g,' ')}</TableCell>
        <TableCell>{row.accuracy?<><Typography fontWeight={700}>{pct(row.accuracy.value)}</Typography><Typography variant="caption">{row.accuracy.label}</Typography></>:'Unavailable'}</TableCell>
        <TableCell>{row.optimization?<><Typography fontWeight={700}>{pct(row.optimization.value)}</Typography><Typography variant="caption">{row.optimization.label}</Typography></>:'Unavailable'}</TableCell>
        <TableCell>{Object.entries(row.metrics).length?Object.entries(row.metrics).map(([key,value])=><Typography variant="caption" display="block" key={key}>{metricText(key,value)}</Typography>):'Unavailable'}</TableCell>
        <TableCell sx={{minWidth:220,maxWidth:360}}><Typography variant="caption" display="block">{row.dataset}</Typography><Typography variant="caption" display="block">{row.split}</Typography><Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>{row.source}</Typography><Typography variant="caption" display="block" color="text.secondary">{row.status}</Typography></TableCell>
      </TableRow>)}
    </TableBody></Table></TableContainer>
    {!!candidates.length&&<Accordion disableGutters sx={{mt:2}}>
      <AccordionSummary expandIcon={<ExpandMoreIcon/>}><Typography fontWeight={600}>Algorithm comparison — {candidates.length} validation candidates</Typography></AccordionSummary>
      <AccordionDetails><Typography variant="caption">Validation results, distinct from held-out test scores. Selected models are marked; lower RMSE is better within the same task.</Typography>
        <TableContainer sx={{maxHeight:520}}><Table size="small" stickyHeader aria-label="Candidate algorithm metrics"><TableHead><TableRow>{['Subsystem / target','Candidate','Selection','Validation RMSE','Validation MAE','Validation R²'].map(x=><TableCell key={x}>{x}</TableCell>)}</TableRow></TableHead><TableBody>
          {candidates.map(row=><TableRow key={row.group+row.target+row.model}><TableCell>{row.group} / {row.target}</TableCell><TableCell>{row.model.replace(/_/g,' ')}</TableCell><TableCell>{row.selected?<Chip size="small" color="success" label="Selected"/>:'Candidate'}</TableCell><TableCell>{fmt(row.metrics.rmse)}</TableCell><TableCell>{fmt(row.metrics.mae)}</TableCell><TableCell>{fmt(row.metrics.r2)}</TableCell></TableRow>)}
        </TableBody></Table></TableContainer>
      </AccordionDetails>
    </Accordion>}
  </Paper>;
}
