import {useEffect, useState} from 'react';
import {useSelector} from 'react-redux';
import apiClient from '../../api/apiClient';
import {latestDvr, isFresh, asNumber} from './turbineCatalog';

const empty = () => ({status:'unavailable', data:null});
export function useTwinData() {
  const auth = useSelector(state => state.auth);
  const suggestion = useSelector(state => state.rto?.suggestion);
  const connected = useSelector(state => state.rtm?.isConnected);
  // Use API data only, never the synthetic RTM Redux seed.
  const [dvr,setDvr] = useState(empty);
  const [rul,setRul] = useState(empty);
  const [clock,setClock] = useState(Date.now);
  const authenticated = Boolean(auth?.isAuthenticated && auth?.token);
  useEffect(() => {
    if (!authenticated) {
      setDvr({status:'sign-in required',data:null});
      setRul({status:'sign-in required',data:null});
      return;
    }
    let active = true, inFlight = false, cycle = 0;
    const controller = new AbortController();
    async function fetchData() {
      if (inFlight) return;
      inFlight=true;
      try {
        const calls = [apiClient.get('/data/dvr/latest',{params:{limit:10},signal:controller.signal,timeout:8000})];
        // RUL batch output changes much more slowly than sensor observations.
        const fetchRul = cycle++ % 6 === 0;
        if (fetchRul) calls.push(apiClient.get('/predict/rul',{signal:controller.signal,timeout:8000}));
        const [d,r] = await Promise.allSettled(calls);
        if (!active) return;
        const record = d.status==='fulfilled' ? latestDvr(d.value.data) : null;
        setDvr({status:record?'received':'unavailable',data:record});
        if (fetchRul) {
          const value = r.status==='fulfilled' ? r.value.data : null;
          const n = asNumber(value?.rul_value);
          const valid = n !== null && n >= 0 && value?.prediction_time;
          setRul({status:valid?'received':'unavailable',data:valid?{...value,rul_value:n}:null});
        }
      } finally {inFlight=false;}
    }
    setDvr({status:'loading',data:null}); setRul({status:'loading',data:null});
    fetchData();
    const timer = setInterval(fetchData,10000);
    return () => {active=false; controller.abort(); clearInterval(timer);};
  },[authenticated]);
  useEffect(()=>{const timer=setInterval(()=>setClock(Date.now()),1000);return ()=>clearInterval(timer);},[]);
  // Expiration is evaluated continuously; do not display an old advisory as validated.
  return {authenticated, dvr, rul, rto:{status:!authenticated?'sign-in required':connected&&suggestion?'received':connected?'awaiting suggestion':'disconnected',data:authenticated&&connected?suggestion:null},
    dvrFresh: isFresh(dvr.data,60_000,clock), rulFresh: isFresh(rul.data,24*3600_000,clock), rtoFresh: isFresh(authenticated&&connected?suggestion:null,120_000,clock)};
}
