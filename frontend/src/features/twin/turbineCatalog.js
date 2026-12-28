// Stable logical IDs used by geometry, route context, and data mapping.
// Geometry is an illustrative twin-shaft representation, not dimensional OEM CAD.
// Only tags that exist in the repository's generic compressor data contract are mapped.
export const COMPONENTS = [
  { id: 'inlet', name: 'Inlet Guide Vanes', group: 'inlet', x: -5.6, color: '#94b9cf', tags: ['Pressure_In', 'Temperature_In', 'Flow_Rate'] },
  { id: 'comp1', name: 'Compressor Stage 1', group: 'compressor', x: -3.9, color: '#8ba6b6', tags: ['Pressure_In', 'Temperature_In', 'Flow_Rate'] },
  { id: 'comp2', name: 'Compressor Stage 2', group: 'compressor', x: -2.0, color: '#648da6', tags: ['Pressure_Out', 'Temperature_Out'] },
  { id: 'combustion', name: 'Combustion Chamber', group: 'combustion', x: 0, color: '#bd9968', tags: [] },
  { id: 'turbine1', name: 'Gas Generator Turbine', group: 'turbine', x: 1.9, color: '#a9a5ae', tags: [] },
  { id: 'turbine2', name: 'Free Power Turbine', group: 'turbine', x: 3.8, color: '#a6b4b8', tags: [] },
  { id: 'exhaust', name: 'Exhaust System', group: 'exhaust', x: 5.7, color: '#819ba5', tags: [] },
  { id: 'shaft', name: 'Twin Shafts', group: 'shaft', x: 0, color: '#8395a3', tags: [], offset: [0, -2.7, 0] },
  { id: 'bearings', name: 'Bearings', group: 'bearings', x: 0, color: '#c8ab73', tags: [], offset: [0, 2.7, 0] },
];

export const TAGS = {
  Pressure_In: ['Inlet pressure', 'bar'],
  Temperature_In: ['Inlet temperature', '°C'],
  Flow_Rate: ['Flow rate', 'dataset units'],
  Pressure_Out: ['Compressor discharge pressure', 'bar'],
  Temperature_Out: ['Compressor outlet temperature', '°C'],
  Vibration: ['System vibration', 'dataset units'],
  Efficiency: ['System efficiency', 'fraction'],
  Load_Factor: ['System load factor', 'fraction'],
  Power_Consumption: ['System power consumption', 'dataset units'],
};
export const SYSTEM_TAGS = ['Vibration', 'Efficiency', 'Load_Factor', 'Power_Consumption'];
export const componentById = id => COMPONENTS.find(c => c.id === id);
export const validComponent = id => Boolean(componentById(id));
export const modulePath = (module, id) => '/' + module + (validComponent(id) ? '?component=' + encodeURIComponent(id) : '');
export const MODULES = [
  { id: 'dvr', name: 'DVR', description: 'Validation & reconciliation' },
  { id: 'rul', name: 'RUL', description: 'Remaining useful life' },
  { id: 'real-time-op', name: 'RTO', description: 'Optimization advisory' },
  { id: 'pdm', name: 'PdM', description: 'Maintenance recommendations' },
];

export const asNumber = value => {
  if (value == null || typeof value === 'boolean' || (typeof value !== 'number' && typeof value !== 'string') || (typeof value === 'string' && !value.trim())) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
};
export const timestampOf = row => {
  const value = row?._time || row?.Timestamp || row?.prediction_time || row?.generated_at;
  return value && Number.isFinite(Date.parse(value)) ? value : null;
};
export const isFresh = (row, maxAge, now = Date.now()) => {
  const t = timestampOf(row);
  if (!t) return false;
  const age = now - Date.parse(t);
  return age >= -60_000 && age <= maxAge;
};
export const latestDvr = records => (Array.isArray(records) ? records : [])
  .filter(row => timestampOf(row))
  .sort((a, b) => Date.parse(timestampOf(b)) - Date.parse(timestampOf(a)))[0] || null;
export const dvrState = row => !row ? 'Unavailable' : !isFresh(row, 60_000) ? 'Stale' :
  row.all_rules_pass === false ? 'Rule failure' :
    row.Data_Corrected === true ? 'Reconciled' : row.all_rules_pass === true ? 'Rules passed' : 'Quality unknown';
export const rtoState = row => !row ? 'Unavailable' : !isFresh(row, 120_000) ? 'Stale' :
  row.validated === true && row.validation_status === 'validated' ? 'Twin validated — advisory' :
    row.validation_status === 'rejected' ? 'Rejected' : 'Not validated';
