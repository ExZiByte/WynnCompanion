'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const controls={},events={},calls=[],beacons=[];let page,button,previousView='';
class Node{
  constructor(){this.dataset={};this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};}
  append(...v){this.children.push(...v);}
  querySelector(s){const k=s.match(/data-wmf="([^"]+)"/)?.[1];if(k)return controls[k]??=new Node();return null;}
  querySelectorAll(){return [];}
  addEventListener(k,v){this.listeners[k]=v;}
  closest(){return this.dataset.wmfOpen?this:null;}
}
const main=new Node(),nav=new Node(),body=new Node(),bread=new Node(),other=new Node();
const doc={body,readyState:'interactive',querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='material-finder'?page??null:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')button=n;if(tag==='section')page=n;return n;},
  querySelectorAll:s=>s==='.view'?[page,other]:s==='.nav'?[button]:[],addEventListener(n,fn){events[n]=fn;}};
let packet={loaded:true,version:'1:1',nodesLoaded:true,nodesChecked:Date.now(),itemsChecked:Date.now(),data:[
 {key:'material:oak_plank',name:'Oak Plank',resource:'OAK',aliases:['Oak Wood'],profession:'woodcutting',materialType:'plank',usedBy:['woodworking','weaponsmithing'],tiers:[1,2,3],level:1,sourceCount:50,wiki:'Woodcutting'},
 {key:'material:der nic',name:'Dernic Oil',resource:'DERNIC',aliases:[],profession:'fishing',materialType:'oil',usedBy:['alchemism'],tiers:[1,2,3],level:105,sourceCount:7,warning:'Ambiguous',wiki:'Fishing'},
 {key:'material:extra_gem',name:'Extra Gem',resource:'EXTRA',aliases:[],profession:'mining',materialType:'gem',usedBy:['jeweling'],tiers:[2],level:125,sourceCount:null,wiki:'Mining'}]};
const ctx={document:doc,window:{scrollTo(){},wynnOpenGatheringLocation:x=>beacons.push(x)},view:'shopping',setView(v){previousView=v;page.hidden=true;},Date,console,toast(){},setInterval(){},fetch:async url=>{calls.push(url);return {ok:true,json:async()=>packet};}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/material-finder.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  events.DOMContentLoaded();
  for(const k of ['tier','profession','used','kind','locations'])controls[k].value='all';controls.sort.value='name';
  ctx.setView('material-finder');await settle();
  assert.equal(calls[0],'/api/materials');assert(!page.hidden);
  assert(controls.list.innerHTML.includes('Oak Plank'));assert(controls.list.innerHTML.includes('Dernic Oil'));
  assert(controls.list.innerHTML.includes('Candidate nodes · verify profession'));
  assert(controls.list.innerHTML.includes('Map unavailable / loading'));
  controls.search.value='oak wood';controls.search.listeners.input();assert(controls.list.innerHTML.includes('Oak Plank'));assert(!controls.list.innerHTML.includes('Dernic Oil'));
  controls.clear.listeners.click();controls.profession.value='fishing';controls.profession.listeners.change();assert(controls.list.innerHTML.includes('Dernic Oil'));assert(!controls.list.innerHTML.includes('Oak Plank'));
  controls.clear.listeners.click();controls.used.value='woodworking';controls.used.listeners.change();assert(controls.list.innerHTML.includes('Oak Plank'));assert(!controls.list.innerHTML.includes('Extra Gem'));
  controls.clear.listeners.click();controls.tier.value='3';controls.tier.listeners.change();assert(!controls.list.innerHTML.includes('Extra Gem'));
  controls.clear.listeners.click();controls.minLevel.value='100';controls.minLevel.listeners.input();assert(controls.list.innerHTML.includes('Extra Gem'));assert(!controls.list.innerHTML.includes('Oak Plank'));
  const b=new Node();b.dataset.wmfOpen='material:extra_gem';page.listeners.click({target:b});assert.equal(beacons[0].key,'material:extra_gem');
  ctx.setView('ingredient-finder');assert(page.hidden);assert.equal(previousView,'ingredient-finder');
  console.log('Material finder UI: alias search, gathering/crafting filters, tier, level, unknown and ambiguous nodes, beacon and navigation passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
