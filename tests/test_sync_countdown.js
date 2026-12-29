'use strict';
const fs=require('fs'), path=require('path'), vm=require('vm'), assert=require('assert');
const file=path.join(__dirname,'../web/profession-sync.js');
const script=fs.readFileSync(file,'utf8').match(/\/\/ BEGIN WYNN_SYNC_COUNTDOWN_V1[\s\S]*?\/\/ END WYNN_SYNC_COUNTDOWN_V1/)[0];
let clock=0, tick, el, requests=0;
const area={prepend(n){el=n;}};
const context={
  document:{querySelector:()=>area,getElementById:()=>el||null,createElement:()=>({dataset:{}}),addEventListener(){}},
  performance:{now:()=>clock},Date,state:null,setInterval(fn,ms){assert.equal(ms,250);tick=fn;},
  fetch(){requests++;throw new Error('Unexpected network request');}
};
vm.createContext(context);vm.runInContext(script,context);
assert.equal(el.textContent,'API sync: Connecting…');
const ready={player:'TestPlayer',enabled:true,status:'ready',nextSyncInMs:20000,lastSuccess:1000000};
function snapshot(data){context.state={professionSync:data};tick();}
snapshot(ready);assert.equal(el.textContent,'API sync in 20s');
clock=1000;tick();assert.equal(el.textContent,'API sync in 19s');
clock=2000;snapshot({...ready,nextSyncInMs:18000});assert.equal(el.textContent,'API sync in 18s');
clock=3000;tick();assert.equal(el.textContent,'API sync in 17s');
clock=19500;snapshot({...ready,nextSyncInMs:500});assert.equal(el.textContent,'API sync in 1s');
clock=20000;tick();assert.equal(el.textContent,'API sync due…');
snapshot({...ready,status:'working',nextSyncInMs:null});assert.equal(el.textContent,'API sync: Syncing…');
snapshot({...ready});assert.equal(el.textContent,'API sync in 20s');
snapshot({...ready,error:'Rate limited',status:'error',nextSyncInMs:120000});assert.equal(el.textContent,'API retry in 2m 00s');
clock=21000;tick();assert.equal(el.textContent,'API retry in 1m 59s');
snapshot({...ready,enabled:false,nextSyncInMs:null});assert.equal(el.textContent,'API sync: Paused');
snapshot({...ready,player:'',nextSyncInMs:null});assert.equal(el.textContent,'API sync: Not connected');
snapshot({...ready});clock=30000;tick();assert.equal(el.textContent,'API sync: Status unavailable');
snapshot({...ready,nextSyncInMs:10000});assert.equal(el.textContent,'API sync in 10s');
assert.equal(requests,0);
console.log('Countdown, actual syncing state, due state, backoff, paused, disconnected, stale snapshot, recovery and zero extra requests passed.');
