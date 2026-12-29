'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const controls={},events={},calls=[],beacons=[];
let page,button,loop,previousView='';
class Node{
  constructor(){this.dataset={};this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};}
  append(...v){this.children.push(...v);}
  querySelector(s){const k=s.match(/data-wif="([^"]+)"/)?.[1];if(k)return controls[k]??=new Node();return null;}
  querySelectorAll(){return [];}
  addEventListener(k,v){this.listeners[k]=v;}
  closest(s){return this.dataset.wifOpen?this:null;}
}
const main=new Node(),nav=new Node(),body=new Node(),bread=new Node(),other=new Node();
const doc={body,readyState:'interactive',querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='ingredient-finder'?page??null:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')button=n;if(tag==='section')page=n;return n;},
  querySelectorAll:s=>s==='.view'?[page,other]:s==='.nav'?[button]:[],
  addEventListener(n,fn){events[n]=fn;}};
const packet={loaded:true,version:1,checked:Date.now(),data:[
  {key:'ingredient:a',name:'Unplanned Ingredient',internalName:'unplanned',tier:3,level:105,professions:['armouring'],sourceCount:3},
  {key:'ingredient:b',name:'Unknown Source',internalName:'unknown',tier:0,level:null,professions:[],sourceCount:0}
]};
const ctx={document:doc,window:{scrollTo(){},wynnOpenGatheringLocation:x=>beacons.push(x)},view:'shopping',setView(v){previousView=v;page.hidden=true;},Date,console,toast(){},setInterval(fn){loop=fn},fetch:async url=>{calls.push(url);return {ok:true,json:async()=>packet};}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/ingredient-finder.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  events.DOMContentLoaded();
  for(const k of ['tier','profession','locations'])controls[k].value='all';controls.sort.value='name';
  ctx.setView('ingredient-finder');await settle();
  assert.equal(calls[0],'/api/ingredients');assert(!page.hidden);
  assert(controls.list.innerHTML.includes('Unplanned Ingredient'));
  assert(controls.list.innerHTML.includes('Unknown Source'));
  assert(controls.list.innerHTML.includes('No points in catalog'));
  controls.tier.value='3';controls.tier.listeners.change();assert(!controls.list.innerHTML.includes('Unknown Source'));
  const b=new Node();b.dataset.wifOpen='ingredient:a';page.listeners.click({target:b});assert.equal(beacons[0].key,'ingredient:a');
  controls.clear.listeners.click();controls.minLevel.value='100';controls.minLevel.listeners.input();assert(controls.list.innerHTML.includes('Unplanned Ingredient'));assert(!controls.list.innerHTML.includes('Unknown Source'));
  ctx.setView('shopping');assert(page.hidden);assert.equal(previousView,'shopping');
  console.log('Ingredient finder UI: full catalog, filtering, unknown locations, and unplanned-item beacon passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
