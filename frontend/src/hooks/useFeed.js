import { useCallback, useEffect, useRef, useState } from 'react';
import apiClient from '../api/apiClient';
export function useFeed(path, interval = 15000) {
  const [state,setState] = useState({data:null,status:'loading',updatedAt:null});
  const generation=useRef(0);
  const busy=useRef(false);
  const refresh=useCallback(async () => {
    if (!path || busy.current) return;
    const id=generation.current;
    busy.current=true;
    try {
      const response=await apiClient.get(path,{timeout:20000});
      if(id===generation.current) setState({data:response.data,status:'connected',updatedAt:new Date()});
    } catch(error) {
      if(id===generation.current) setState({data:null,status:error?.response?.status===401?'authentication required':'unavailable',updatedAt:null});
    } finally { if(id===generation.current) busy.current=false; }
  },[path]);
  useEffect(()=>{
    generation.current+=1;busy.current=false;
    setState({data:null,status:path?'loading':'unavailable',updatedAt:null});refresh();
    const timer=path?setInterval(refresh,interval):null;
    return ()=>{generation.current+=1;busy.current=false;if(timer)clearInterval(timer);};
  },[path,interval,refresh]);
  return {...state,refresh};
}
