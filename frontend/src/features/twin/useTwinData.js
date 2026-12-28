import {useEffect, useState} from 'react';
import {useSelector} from 'react-redux';
import apiClient from '../../api/apiClient';
import {latestDvr, isFresh, asNumber} from './turbineCatalog';

const empty = () => ({status:'unavailable', data:null});
const initial = mode => ({mode,dvr:empty(),rul:empty(),rto:empty(),pdm:empty(),components:empty()});
const received = data => ({status:data?'received':'unavailable',data:data||null});
const example = (result, source = "static_synthetic_fixture") => {
  const payload = result.status === 'fulfilled' ? result.value.data : null;
  return payload?.mode === 'demo' && payload?.source === source &&
    payload?.read_only === true && payload?.plant_data === false ? payload.data : null;
};
const validRul = value => {
  const n = asNumber(value?.rul_value);
  return n !== null && n >= 0 && value?.prediction_time ? {...value,rul_value:n} : null;
};
export function useTwinData() {
  const auth = useSelector(state => state.auth);
  const suggestion = useSelector(state => state.rto?.suggestion);
  const connected = useSelector(state => state.rtm?.isConnected);
  const authenticated = Boolean(auth?.isAuthenticated && auth?.token);
  const mode = authenticated?'operational':'demo';
  const [records,setRecords] = useState(()=>initial(mode));
  const [clock,setClock] = useState(Date.now);

  useEffect(() => {
    let active = true, inFlight = false, cycle = 0;
    const controller = new AbortController();
    const get=(path,params)=>apiClient.get(path,{params,signal:controller.signal,timeout:8000});
    async function fetchData() {
      if (inFlight) return;
      inFlight=true;
      try {
        if (!authenticated) {
          const [d,r,o,p,c] = await Promise.allSettled(['dvr','rul','rto','pdm','components'].map(name=>get('/demo/'+name)));
          if (active) setRecords({mode,dvr:received(latestDvr(example(d))),rul:received(validRul(example(r))),
            rto:received(example(o)),pdm:received(example(p)),components:received(example(c,"synthetic_live_model"))});
          return;
        }
        const calls=[get('/data/dvr/latest',{limit:10})];
        const fetchRul=cycle++%6===0;
        if(fetchRul) calls.push(get('/predict/rul'));
        const [d,r]=await Promise.allSettled(calls);
        if (!active) return;
        setRecords(prev=>{
          const result={...prev,mode,dvr:received(latestDvr(d.status==='fulfilled'?d.value.data:null))};
          if(fetchRul) {
            const value=validRul(r.status==='fulfilled'?r.value.data:null);
            result.rul=received(value); result.pdm=received(value);
          }
          return result;
        });
      } finally {inFlight=false;}
    }
    setRecords(initial(mode));
    fetchData();
    const timer=setInterval(fetchData,authenticated?10000:5000);
    return ()=>{active=false;controller.abort();clearInterval(timer);};
  },[authenticated,mode]);
  useEffect(()=>{const timer=setInterval(()=>setClock(Date.now()),1000);return ()=>clearInterval(timer);},[]);
  // Never show data from the previous session or substitute fixtures for missing operational data.
  const {dvr,rul,pdm,components,rto:demoRto}=records.mode===mode?records:initial(mode);
  const rto=authenticated?{status:connected&&suggestion?'received':connected?'awaiting suggestion':'disconnected',data:connected?suggestion:null}:demoRto;
  return {authenticated,mode,dvr,rul,pdm,rto,components,componentFresh:!authenticated&&isFresh(components.data,20000,clock),
    dvrFresh:authenticated&&isFresh(dvr.data,60_000,clock),
    rulFresh:authenticated&&isFresh(rul.data,24*3600_000,clock),
    rtoFresh:authenticated&&isFresh(rto.data,120_000,clock)};
}
