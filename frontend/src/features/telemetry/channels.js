// Replay channels are global compressor measurements, not certified per-stage instrumentation.
export const PARTS = [
  { id:'inlet', label:'Inlet / IGV', signals:['Pressure_In','Temperature_In','Flow_Rate'], rules:['rule_pressure_in','rule_temperature_in','rule_flow_rate'] },
  { id:'compressor', label:'Compressor', signals:['Pressure_In','Pressure_Out','Flow_Rate','Temperature_Out','Efficiency','Vibration'], rules:['rule_pressure_diff','rule_flow_rate','rule_efficiency'] },
  { id:'combustion', label:'Combustion chamber', signals:[], rules:[] },
  { id:'turbine', label:'Turbine stages', signals:[], rules:[] },
  { id:'exhaust', label:'Exhaust', signals:[], rules:[] },
  { id:'bearings', label:'Bearings', signals:[], rules:[] },
  { id:'shaft', label:'Main shaft', signals:[], rules:[] },
];
export const SIGNALS = ['Pressure_In','Pressure_Out','Temperature_In','Temperature_Out','Ambient_Temperature','Flow_Rate','Efficiency','Power_Consumption','Load_Factor','Vibration','Frequency','Amplitude','Phase_Angle','Humidity','Air_Pollution','Fuel_Quality','Maintenance_Quality','Density','Viscosity','Velocity','Mass','Stiffness','Damping','vib_rms','vib_std','vib_max','vib_min','vib_mean','Pressure_In_Filtered','Temperature_In_Filtered','Flow_Rate_Filtered','Vibration_Filtered'];
export const numeric = value => typeof value === 'number' && Number.isFinite(value);
export function formatValue(value, field = '') {
  if (numeric(value)) return field === 'Efficiency' || field === 'Load_Factor' || field === 'Data_Quality_Score' ? (value * 100).toFixed(2) + '%' : value.toLocaleString('en-US',{maximumFractionDigits:5});
  if (typeof value === 'boolean') return value ? 'True' : 'False';
  if (typeof value === 'string' && value.trim()) return value;
  return 'Unavailable';
}
export function latestDvr(records) {
  if (!Array.isArray(records)) return null;
  const valid = records.filter(row => row && Number.isFinite(Date.parse(row._time)));
  const latest = Math.max(...valid.map(row => Date.parse(row._time)));
  if (!Number.isFinite(latest)) return null;
  const merged = {};
  for (const row of valid.filter(row=> Date.parse(row._time) === latest)) {
    for (const [key,value] of Object.entries(row)) {
      if (value !== null && value !== undefined && !['table','result','_start','_stop','_measurement'].includes(key)) merged[key] = value;
    }
  }
  return merged;
}
export function componentState(part, dvr, rul) {
  const checks = part.rules.map(key=>dvr?.[key]).filter(value=>typeof value === 'boolean');
  if (part.id === 'bearings' && numeric(rul?.rul_value) && Array.isArray(rul.recommendations) &&
      rul.recommendations.some(row=>/bearing/i.test(row.component || ''))) {
    return rul.recommendations.some(row=>/bearing/i.test(row.component || '') && /critical|high/i.test(row.urgency || '')) ? 'warning' : 'unknown';
  }
  return checks.includes(false) ? 'warning' : checks.length && checks.length === part.rules.length ? 'normal' : 'unknown';
}
