'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const events={},controls={},authControls={},calls=[],notes=[];
let page,auth,navButton,tick,priorView='shopping',now=Date.now();
class Node {
  constructor(){this.dataset={};this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};}
  append(...a){this.children.push(...a);}
  querySelector(s){const w=s.match(/data-wwe="([^"]+)"/)?.[1];if(w)return controls[w]??=new Node();
    const a=s.match(/data-wau="([^"]+)"/)?.[1];if(a)return authControls[a]??=new Node();return null;}
  querySelectorAll(){return [];}
  addEventListener(n,fn){this.listeners[n]=fn;}
  closest(){return this;}
}
const main=new Node(),nav=new Node(),settings=new Node(),bread=new Node(),body=new Node();
settings.hidden=true;
const doc={body,readyState:'interactive',activeElement:null,
  querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='world-events'?page??null:id==='settings'?settings:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')navButton=n;if(tag==='section'){if(!page)page=n;else auth=n;}return n;},
  querySelectorAll:s=>s==='.view'?[page,settings]:s==='.nav'?[navButton]:[],
  addEventListener(n,fn){events[n]=fn;}
};
const packet={version:1,checked:now,busy:false,error:'',intervalSeconds:120,nextInMs:120000,alerts:{mode:'off',leadMinutes:5,favorites:{},updatedAt:1,desktopAvailable:true},alertDue:false,data:[
  {id:'e1',name:'Fixture event',level:65,difficulty:'HARD',length:'SHORT',schedule:now+120000,
    locations:[{event:{x:10,y:64,z:-23},spawn:null,reward:null}],requirements:[{type:'COMBAT_LEVEL',value:60}],rewards:{65:['Reward']}},
  {id:'e2',name:'Unscheduled event',level:10,difficulty:'EASY',length:'SHORT',schedule:null,locations:[],requirements:[],rewards:{}}
]};
const authStatus={configured:false,authenticated:false,mode:'guest',warning:'',buckets:{MAP:null,PLAYER:null}};
const notifications=[];function Notification(title,opts){notifications.push({title,opts});}Notification.permission='granted';Notification.requestPermission=async()=> 'granted';
const ctx={Notification,document:doc,window:{scrollTo(){},focus(){}},view:'shopping',state:{wynnApi:authStatus},setView(v){priorView=v;page.hidden=true;settings.hidden=v!=='settings';},Date,console,
  navigator:{clipboard:{writeText:async x=>notes.push(x)}},toast:(text)=>notes.push(text),
  setInterval(fn){tick=fn},fetch:async(url,opts)=>{
    calls.push({url,opts});
    if(url==='/api/world-events')return {ok:true,json:async()=>packet};
    if(url==='/api/world-events/alerts'){
      const p=JSON.parse(opts.body);
      if(p.action==='favorite'){packet.alerts={...packet.alerts,updatedAt:packet.alerts.updatedAt+1,favorites:p.favorite?{[p.id]:'Fixture event'}:{}};return {ok:true,json:async()=>packet.alerts};}
      if(p.action==='settings'){packet.alerts={...packet.alerts,updatedAt:packet.alerts.updatedAt+1,mode:p.mode,leadMinutes:p.leadMinutes};packet.alertDue=true;return {ok:true,json:async()=>packet.alerts};}
      if(p.action==='claim'){packet.alertDue=false;return {ok:true,json:async()=>({alerts:[{id:'e1@123',title:'Fixture event — World Event',body:'Scheduled in 2 min.'}]})};}
    }
    if(url==='/api/world-events/beacon')return {ok:true,json:async()=>({status:'queued'})};
    if(url==='/api/wynn-auth')return {ok:true,json:async()=>({configured:true,mode:'authenticated',authenticated:true,buckets:{MAP:{remaining:119,limit:120,resetAt:Date.now()+30000,observedAt:Date.now()}},message:'Authenticated token saved.'})};
    throw Error('Unexpected request');
  }};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/world-events.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  events.DOMContentLoaded();
  assert(page.hidden);ctx.setView('world-events');await settle();
  assert(!page.hidden);assert.equal(calls.length,1);
  assert(controls.list.innerHTML.includes('Fixture event'));
  assert(!controls.list.innerHTML.includes('Unscheduled event'));
  assert(controls.next.textContent.includes('2m'));
  assert(controls.list.innerHTML.includes('10, 64, -23'));
  controls.filter.value='all';controls.filter.listeners.change();assert(controls.list.innerHTML.includes('Unscheduled event'));
  const button=new Node();button.dataset={wweBeacon:'e1',index:'0'};
  await page.listeners.click({target:button,preventDefault(){}});
  assert.equal(calls.at(-1).url,'/api/world-events/beacon');
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{event:'e1',location:0});
  const star=new Node();star.dataset.wweFavorite='e1';
  await page.listeners.click({target:star,preventDefault(){}});
  controls.filter.value='favorites';controls.filter.listeners.change();assert(controls.list.innerHTML.includes('Fixture event'));assert(!controls.list.innerHTML.includes('Unscheduled event'));
  assert(controls.list.innerHTML.includes('aria-pressed="true"'));
  controls.alertMode.value='browser';controls.alertLead.value='5';await controls.saveAlerts.listeners.click();await settle();await settle();
  assert.equal(notifications.length,1);assert(notifications[0].title.includes('Fixture event'));
  ctx.setView('settings');assert(page.hidden);assert.equal(priorView,'settings');
  tick();assert(authControls.status.textContent.includes('Guest mode'));
  auth.querySelector('[data-wau="token"]').value='fixture-only-test-token';
  await authControls.save.listeners.click();
  assert.equal(authControls.token.value,'');
  assert(authControls.status.textContent.includes('Authenticated'));
  assert(authControls.rates.innerHTML.includes('119 / 120'));
  assert(!authControls.status.textContent.includes('fixture-only-test-token'));
  assert.equal(JSON.parse(calls.at(-1).opts.body).action,'save');
  console.log('World event UI: countdown, upcoming and all filters, coordinate/beacon payload, guest status and masked authentication settings passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});
