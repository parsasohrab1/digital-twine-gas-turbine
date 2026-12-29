import { PARTS, latestDvr, formatValue, componentState } from './channels';

test('missing data is unavailable and genuine zero is preserved',()=>{
  expect(formatValue(undefined)).toBe('Unavailable');
  expect(formatValue(NaN)).toBe('Unavailable');
  expect(formatValue(0)).toBe('0');
});
test('DVR values never cross timestamps',()=>{
  const current='2026-12-29T10:00:01Z', old='2026-12-29T10:00:00Z';
  expect(latestDvr([{_time:old, Pressure_In:6},{_time:current, Temperature_In:20},{_time:current, all_rules_pass:false}])).toEqual({_time:current, Temperature_In:20, all_rules_pass:false});
});
test('unmapped assemblies remain unknown, and compressor rules use actual Boolean results',()=>{
  const compressor=PARTS.find(p=>p.id==='compressor');
  const turbine=PARTS.find(p=>p.id==='turbine');
  expect(turbine.signals).toEqual([]);
  expect(componentState(turbine,{rule_pressure_diff:true},null)).toBe('unknown');
  expect(componentState(compressor,{},null)).toBe('unknown');
  expect(componentState(compressor,{rule_pressure_diff:false},null)).toBe('warning');
});
