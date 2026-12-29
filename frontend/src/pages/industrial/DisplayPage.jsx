/**
 * Gauge values are sourced only from the replayed InfluxDB stream.
 * A missing channel is not represented as a numerical value.
 */
import React, { useState, useEffect } from 'react';
import { Box, Grid, Typography, Paper, Chip, Button } from '@mui/material';
import { Link } from 'react-router-dom';
import CircularGauge from '../../components/gauges/CircularGauge';
import DigitalTwinExplodedPanel from '../../components/3d/DigitalTwinExplodedPanel';
import apiClient from '../../api/apiClient';

const groups = [
  { title: 'Frequency', channels: [
    ['Frequency', 'Frequency', 'Hz', 1000],
    ['Amplitude', 'Amplitude', '', 100],
    ['Vibration', 'Vibration', '', 10],
    ['vib_rms', 'Vibration RMS', '', 10],
  ] },
  { title: 'Pressure & flow', channels: [
    ['Pressure_In', 'Inlet pressure', 'bar', 40],
    ['Pressure_Out', 'Outlet pressure', 'bar', 40],
    ['Flow_Rate', 'Flow rate', '', 1000],
    ['Pressure_In_Filtered', 'Filtered inlet pressure', 'bar', 40],
  ] },
  { title: 'Temperature', channels: [
    ['Temperature_In', 'Inlet temperature', '°C', 800],
    ['Temperature_Out', 'Outlet temperature', '°C', 800],
    ['Ambient_Temperature', 'Ambient temperature', '°C', 80],
    ['Temperature_In_Filtered', 'Filtered inlet temperature', '°C', 800],
  ] },
  { title: 'Performance & condition', channels: [
    ['Efficiency', 'Efficiency', '%', 100, 100],
    ['Load_Factor', 'Load factor', '%', 100, 100],
    ['Power_Consumption', 'Power consumption', '', 100000],
    ['Humidity', 'Humidity', '%', 100],
  ] },
];

const DisplayPage = () => {
  const [snapshot, setSnapshot] = useState(null);
  const [status, setStatus] = useState('Connecting');

  useEffect(() => {
    let mounted = true;
    let busy = false;
    const fetchData = async () => {
      if (busy) return;
      busy = true;
      try {
        const response = await apiClient.get('/data/real-time',{timeout:10000});
        if (!mounted) return;
        const available = response.data?.status === 'available';
        if (available) setSnapshot(response.data);
        setStatus(available && response.data.source === 'offline_master_dataset_replay' ? 'Offline replay - advancing' : available ? 'Dataset replay • connected' : 'Waiting - last received values, if present');
      } catch {
        if (mounted) {
          setStatus('Connection interrupted - last received values, if present');
        }
      } finally {
        busy = false;
      }
    };
    fetchData();
    const interval = setInterval(fetchData, 5000);
    return () => { mounted = false; clearInterval(interval); };
  }, []);

  return (
    <Box sx={{ width: '100%', height: '100%' }}>
      <Box sx={{ mb: 3 }}><DigitalTwinExplodedPanel compact /></Box>
      <Button component={Link} to="/model-performance" variant="contained" sx={{mb:2}}>Model accuracy &amp; algorithm optimization</Button>
      <Box sx={{ mb: 3, display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap' }}>
        <Chip label={status} color={snapshot && /connected|advancing/.test(status) && !status.includes('interrupted') ? 'success' : 'warning'} />
        <Typography variant="body2" color="text.secondary">
          Synthetic project dataset replay — not field telemetry.
          {snapshot?.recorded_timestamp ? ' | Dataset sample: '+snapshot.recorded_timestamp+' | ' : ''}{snapshot?.timestamp ? ' Updated: ' + new Date(snapshot.timestamp).toLocaleString() : ''}
        </Typography>
      </Box>
      <Grid container spacing={3}>
        {groups.map(group => (
          <Grid item xs={12} key={group.title}>
            <Paper sx={{ p: 2, backgroundColor: '#0a0a0a', border: '2px solid #8BC34A' }}>
              <Typography variant="h6" sx={{ color: '#8BC34A', mb: 2, fontWeight: 600 }}>{group.title}</Typography>
              <Grid container spacing={2}>
                {group.channels.map(([field, label, unit, max, multiplier = 1]) => {
                  const raw = snapshot?.signals?.[field];
                  const value = typeof raw === 'number' && Number.isFinite(raw) ? raw * multiplier : '—';
                  return (
                    <Grid item xs={6} sm={4} md={3} key={field}>
                      <CircularGauge value={value} min={0} max={max} label={label} unit={unit} width={140} height={140} />
                    </Grid>
                  );
                })}
              </Grid>
            </Paper>
          </Grid>
        ))}
      </Grid>
    </Box>
  );
};

export default DisplayPage;