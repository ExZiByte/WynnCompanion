'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const controls={},events={},calls=[];let page,button,previousView='';
class Node{
  constructor(){this.dataset={};this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};this.checked=false;this.disabled=false;}
  append(...v){this.children.push(...v);}
  querySelector(s){const k=s.match(/data-wao="([^"]+)"/)?.[1];if(k)return controls[k]??=new Node();return null;}
  querySelectorAll(){return [];}
  addEventListener(k,v){this.listeners[k]=v;}
  closest(){return this.dataset.waoFilter?this:null;}
  focus(){}
}
const main=new Node(),nav=new Node(),body=new Node(),bread=new Node(),other=new Node();
const doc={body,readyState:'interactive',querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='account-overview'?page??null:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')button=n;if(tag==='section')page=n;return n;},
  querySelectorAll:s=>s==='.view'?[page,other]:s==='.nav'?[button]:[],addEventListener(n,fn){events[n]=fn;}};
const timestamp=Date.now(),row={key:'MATERIAL:1:oak_paper',name:'Oak Paper',type:'MATERIAL',tier:1,count:12};
const packet={playerUuid:'owner',username:'Fixture',activeCharacter:'characterA',profileChecked:timestamp,
 characters:[{uuid:'characterA',active:true,type:'MAGE',label:'Mage · A',combatLevel:105,craftingUnlocked:1,professions:{scribing:{level:117}},inventory:{inventory:4,trackedTypes:2,timestamp},completion:{quests:12}},{uuid:'characterB',type:'ARCHER',combatLevel:40,craftingUnlocked:null,professions:{},completion:{}}],
 craftingProfessions:['scribing'],gatheringProfessions:['mining'],shared:{accountBank:12,timestamp,bankIncomplete:true},current:{inventory:4,accountBank:12,characterBank:3,miscBucket:0,trackedTypes:2,timestamp},captureReason:'',
 locations:[{id:'shared',label:'Shared account bank',timestamp,bankIncomplete:true,rows:[row]},{id:'characterA:inventory',label:'Mage inventory',timestamp,bankIncomplete:false,rows:[{...row,count:4}]},{id:'current:inventory',label:'Current bridge',timestamp,bankIncomplete:false,rows:[{...row,count:4}]}]};
const ctx={document:doc,window:{scrollTo(){}},view:'shopping',setView(v){previousView=v;page.hidden=true;},Date,console,toast(){},setInterval(){},fetch:async(url,o)=>{calls.push({url,o});return {ok:true,json:async()=>url.endsWith('/capture')?{message:'Captured'}:packet};}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/account-overview.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  events.DOMContentLoaded();
  controls.location.value='saved';controls.type.value='all';
  ctx.setView('account-overview');await settle();
  assert.equal(calls[0].url,'/api/account-overview');assert(!page.hidden);
  assert(controls.cards.innerHTML.includes('Mage'));assert(controls.cards.innerHTML.includes('Archer'));
  assert(controls.items.innerHTML.includes('Shared account bank'));assert(controls.items.innerHTML.includes('Mage inventory'));assert(!controls.items.innerHTML.includes('Current bridge'));
  controls.location.value='current';controls.location.listeners.change();assert(controls.items.innerHTML.includes('Current bridge'));assert(!controls.items.innerHTML.includes('Shared account bank'));
  controls.search.value='not found';controls.search.listeners.input();assert(controls.items.innerHTML.includes('No matching'));
  assert(controls.capture.disabled);controls.confirm.checked=true;controls.confirm.listeners.change();assert(!controls.capture.disabled);
  await controls.capture.listeners.click();await settle();
  const call=calls.find(c=>c.url.endsWith('/capture'));assert(call);assert.equal(JSON.parse(call.o.body).character,'characterA');assert(controls.capture.disabled);
  ctx.setView('shopping');assert(page.hidden);assert.equal(previousView,'shopping');
  console.log('Account overview UI: all characters, storage scopes, search, capture confirmation, and navigation passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
