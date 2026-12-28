import {asNumber,latestDvr,dvrState,rtoState,componentById,modulePath,isFresh} from './turbineCatalog';
test('missing and invalid fields never become zero; real zero is preserved',()=>{
 for (const v of [null,undefined,'',true,NaN,Infinity,{},'not numeric']) expect(asNumber(v)).toBeNull();
 expect(asNumber('0')).toBe(0);
 expect(asNumber(0)).toBe(0);
});
test('latest DVR uses timestamp, flags stale readings and honors backend quality',()=>{
 const old={_time:new Date(Date.now()-120000).toISOString(),all_rules_pass:true};
 const fresh={_time:new Date().toISOString(),all_rules_pass:true,Data_Corrected:true};
 expect(latestDvr([fresh,old,{}])).toBe(fresh);
 expect(dvrState(old)).toBe('Stale'); expect(dvrState(fresh)).toBe('Reconciled');
 expect(dvrState({...fresh,all_rules_pass:false})).toBe('Rule failure');
 expect(isFresh({},1000)).toBe(false);
});
test('only explicit, fresh validated RTO is described as an advisory',()=>{
 const fresh={generated_at:new Date().toISOString(),validated:true,validation_status:'validated'};
 expect(rtoState(fresh)).toBe('Twin validated — advisory');
 expect(rtoState({...fresh,validated:false})).toBe('Not validated');
 expect(rtoState({...fresh,generated_at:'2020-01-01T00:00:00Z'})).toBe('Stale');
 expect(rtoState(null)).toBe('Unavailable');
});
test('selections share stable routes; unspecified component tags remain unavailable',()=>{
 expect(modulePath('pdm','bearings')).toBe('/pdm?component=bearings');
 expect(modulePath('pdm','garbage')).toBe('/pdm');
 expect(componentById('turbine1').tags).toEqual([]);
});
