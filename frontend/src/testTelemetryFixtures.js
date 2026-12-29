// Deterministic unit-test fixtures only. Production never uses these values.
export function telemetryResponse(path) {
  const time=new Date().toISOString();
  if(path.startsWith('/data/real-time'))return {status:'available',source:'influxdb_replay',simulation:true,timestamp:time,signals:{Pressure_In:3.5,Temperature_In:21,Temperature_Out:180,Efficiency:0.84,Vibration:1.2}};
  if(path.startsWith('/data/dvr'))return [{_time:time,all_rules_pass:true,rule_pressure_in:true,rule_temperature_in:true,rule_flow_rate:true,rule_pressure_diff:true,rule_efficiency:true}];
  if(path.startsWith('/data/series'))return {records:[{time,value:3.5}],status:'available'};
  if(path==='/predict/rul')return {rul_value:240.5,prediction_time:time,recommendations:[{id:1,component:'Bearing',action:'Inspect',urgency:'High'}]};
  if(path==='/predict/predict_vibration')return [{Vibration:1.2}];
  if(path==='/rto/suggestion')return {suggestion_text:'Review efficiency advisory',generated_at:time,advisory_only:true};
  if(path==='/rto/efficiency_history')return [{time,efficiency:84}];
  if(path==='/data/operations')return {timestamp:time,services:{Kafka:'up',MySQL:'up',Grafana:'up'},counts:{compressor_data:100,alarms:1},kafka_offsets:{'sensors-raw':100},metrics:{processed:99},alarms:[{id:1,timestamp:time,alert_type:'Vibration spike',details:'Recorded alert',urgency:'High',acknowledged:false}]};
  return {};
}
