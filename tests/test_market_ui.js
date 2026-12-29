'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const events={},controls={},modal={},auth={},calls=[];
let page,dialog,authPanel,navButton,loop;
class Node{
  constructor(){this.dataset={};this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};}
  append(...v){this.children.push(...v);}
  querySelector(s){for(const [prefix,obj] of [['wmt',controls],['wmf',modal],['wmk',auth]]){const key=s.match(new RegExp('data-'+prefix+'="([^"]+)"'))?.[1];if(key)return obj[key]??=new Node();}return null;}
  querySelectorAll(){return [];}
  addEventListener(k,v){this.listeners[k]=v;}
  closest(s){if(s==='[data-wmt-tab]')return this.dataset.wmtTab?this:null;if(s==='[data-wmt-action]')return this.dataset.wmtAction?this:null;return null;}
}
const main=new Node(),nav=new Node(),settings=new Node(),bread=new Node(),body=new Node();
settings.hidden=true;
const doc={body,readyState:'interactive',activeElement:null,querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='market-tracker'?page??null:id==='settings'?settings:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')navButton=n;if(tag==='section'){if(!page)page=n;else authPanel=n;}if(tag==='dialog')dialog=n;return n;},
  querySelectorAll:s=>s==='.view'?[page,settings]:s==='.nav'?[navButton]:[],
  addEventListener(n,fn){events[n]=fn;}};
const fixture={contracts:[{id:'abc',name:'Oak Wood',type:'MATERIAL',tier:1,navKey:'MATERIAL:1:oak_wood',profession:'Woodcutting',source:'direct',buyer:'Nate',active:true,cancelled:false,expired:false,remaining:128,quantity:128,needed:64,gathered:64,unitPrice:32,payout:4096,paid:0,delivered:0,stock:40,stockLive:true,estimatedHourly:15360,estimatedMinutes:8,createdAt:1,verifiedAt:1,expiresAt:null}],summary:{active:1,openQuantity:128,potentialPayout:4096,earnings:0,professions:{}},history:[],catalog:[],intervalSeconds:120};
const navigation=[];
const ctx={document:doc,window:{scrollTo(){},wynnOpenGatheringLocation:x=>navigation.push(x)},view:'shopping',setView(v){page.hidden=true;settings.hidden=v!=='settings';},Date,console,URLSearchParams,toast(){},setInterval(fn){loop=fn;},fetch:async(url,opts)=>{
  calls.push({url,opts});
  if(url==='/api/market/board')return {ok:true,json:async()=>fixture};
  if(url==='/api/market/auth')return {ok:true,json:async()=>({configured:true,authenticated:true,warning:'',message:'Key validated.'})};
  if(url.startsWith('/api/market/listings?'))return {ok:true,json:async()=>({rows:[{name:'Oak Wood',amount:64,listingPrice:16,tier:1,type:'Material',timestamp:'2026-12-29T12:00:00Z'}],page:1,totalPages:1,totalItems:1,checked:Date.now()})};
  throw Error('Unexpected request');
}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/market-tracker.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  events.DOMContentLoaded();controls.filter.value='active';controls.sort.value='payout';ctx.setView('market-tracker');await settle();
  assert(!page.hidden);assert.equal(controls.payout.textContent,'1 LE');assert(controls.contracts.innerHTML.includes('Direct request'));assert(controls.contracts.innerHTML.includes('Place beacon'));
  const btn=new Node();btn.dataset={wmtAction:'beacon',id:'abc'};await page.listeners.click({target:btn});assert.equal(navigation[0].key,'MATERIAL:1:oak_wood');
  btn.dataset.wmtAction='compare';await page.listeners.click({target:btn});await settle();assert(calls.at(-1).url.includes('name=Oak+Wood'));assert(controls.marketRows.innerHTML.includes('Reported price'));assert(controls.marketStatus.textContent.includes('not buy offers'));
  ctx.setView('settings');await settle();assert(page.hidden);assert(auth.status.textContent.includes('Authenticated'));
  authPanel.querySelector('[data-wmk="key"]').value='fixture-only-test-api-key';await auth.save.listeners.click();await settle();assert.equal(auth.key.value,'');
  const post=calls.find(x=>x.url==='/api/market/auth'&&x.opts?.method==='POST');assert.equal(JSON.parse(post.opts.body).action,'save');assert(!auth.status.textContent.includes('fixture-only-test-api-key'));
  console.log('Gathering contract UI: open demand, navigation, sale reference and password handling passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});
