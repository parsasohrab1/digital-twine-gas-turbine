// Run against an already-started local preview; uses a fresh isolated browser profile.
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import WebSocket from 'ws';
const base=process.env.SMOKE_URL||'http://127.0.0.1:5178';
const profile=await mkdtemp(join(tmpdir(),'sgt-guest-'));
const browser=spawn(process.env.CHROME_PATH||'chromium', ['--headless=new','--window-size=1440,900','--no-first-run','--no-default-browser-check','--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
let ws;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function waitFor(fn,description,timeout=40000) {
  const start=Date.now();
  while(Date.now()-start<timeout){try {const result=await fn();if(result)return result;}catch{} await delay(300);}
  throw Error('Timed out: '+description);
}
try {
 const port=await waitFor(async()=>Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]),'Chrome devtools');
 const target=await waitFor(async()=>(await (await fetch('http://127.0.0.1:'+port+'/json/list')).json()).find(t=>t.type==='page'),'page target');
 ws=new WebSocket(target.webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{ws.once('open',resolve);ws.once('error',reject);});
 let seq=0; const pending=new Map(),errors=[],responses=new Map(),protectedRequests=[];
 ws.on('message',raw=>{const m=JSON.parse(raw);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}} else if(m.method==='Runtime.exceptionThrown'){errors.push(m.params.exceptionDetails.text+' '+(m.params.exceptionDetails.exception?.description||''));} else if(m.method==='Network.responseReceived'){responses.set(m.params.response.url,m.params.response.status);} else if(m.method==='Network.requestWillBeSent'){const u=m.params.request.url;if(u.includes('/api/control/')||u.includes('/api/auth/')||u.includes('/api/data/dvr/')||u.includes('/api/predict/rul'))protectedRequests.push(u);}});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
 await send('Runtime.enable');await send('Network.enable');await send('Page.enable');
 const navigate=async(path,expected)=>{
   await send('Page.navigate',{url:base+path});
   await waitFor(()=>evaluate('location.pathname==='+JSON.stringify(path)+'&&document.body.innerText.includes('+JSON.stringify(expected)+')'),'route '+path);
   assert.equal(await evaluate('document.body.innerText.includes("Sign in to access")'),false);
   assert.equal(responses.get(base+path),200);
   console.log('PASS',path,200,expected);
 };
 await navigate('/','Example fixture');
 await waitFor(()=>evaluate('document.querySelector("canvas")!==null'),'3D canvas');
 await waitFor(()=>evaluate('document.querySelectorAll("[data-component]").length===9 && [...document.querySelectorAll("[data-component]")].every(e=>e.innerText.includes("% sim."))'),'nine live simulated components');
 console.log('PASS all nine components have live simulated temperature and health');
 for (const [path,expected] of [['/dvr?component=comp2','DVR · data quality'],['/rul','28 days'],['/real-time-op','Illustrative advisory'],['/pdm','Example inspection checklist review']]) {
   if(path.includes('?')) {
     await send('Page.navigate',{url:base+path});
     await waitFor(()=>evaluate('location.pathname==="/dvr" && document.body.innerText.includes("Example fixture") && document.body.innerText.includes("Compressor Stage 2")'),'DVR component route');
     assert.equal(responses.get(base+path),200);console.log('PASS',path,200,expected);
   } else await navigate(path,expected);
 }
 await navigate('/control','Control visualization only');
 assert.deepEqual(protectedRequests,[]);
 const clicked=await evaluate('Array.from(document.querySelectorAll("button")).find(e=>e.innerText.trim()==="Login")?.click();true');
 assert(clicked);await waitFor(()=>evaluate('location.pathname==="/login" && document.body.innerText.includes("Optional account access")'),'optional Login');
 await evaluate('Array.from(document.querySelectorAll("a,button")).find(e=>e.innerText.trim()==="Back to dashboard")?.click();true');
 await waitFor(()=>evaluate('location.pathname==="/" && document.body.innerText.includes("Example fixture")'),'back to dashboard');
 for(const mod of ['dvr','rul','rto','pdm'])assert.equal(responses.get(base+'/api/demo/'+mod),200);
 assert.deepEqual(errors,[]);
 console.log('PASS optional Login and return; all four demo APIs 200; no protected requests or uncaught browser exceptions');
}finally{ws?.close();browser.kill();await delay(500);await rm(profile,{recursive:true,force:true,maxRetries:3,retryDelay:300}).catch(()=>{});}
