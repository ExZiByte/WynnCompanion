'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const A='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222',K='MATERIAL:1:gudgeon_oil';
const events={},controls={},classes=new Set(),posted=[];
let page,navButton,tick, currentView='shopping', selected=[A,B], logged=0;
class Node {
 constructor(){this.dataset={};this.children=[];this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.classList={add:c=>classes.add(c),remove:c=>classes.delete(c),toggle(){}};}
 append(...x){this.children.push(...x);}
 querySelector(s){const key=s.match(/data-wac="([^"]+)"/)?.[1];return key?(controls[key]??=new Node()):null;}
 querySelectorAll(){return []}
 addEventListener(name,fn){this.listeners[name]=fn}
 contains(){return false}
 closest(){return this}
 checkValidity(){return true}
}
const main=new Node(),nav=new Node(),body=new Node(),bread=new Node(),root={dataset:{wynnAccountBeacon:'true'}};
const document={body,documentElement:root,activeElement:null,
 querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
 getElementById:id=>id==='account'?page?.id==='account'?page:null:id==='breadcrumb'?bread:null,
 createElement(tag){const n=new Node();if(tag==='section')page=n;if(tag==='button')navButton=n;return n;},
 querySelectorAll:s=>s==='.view'?[page]:s==='.nav'?[navButton]:[],
 dispatchEvent(e){events[e.type]=e.detail;}};
function packet(detail){
 const chars=[{id:A,label:'Mage',eligible:true,primary:true,active:true,levels:{scribing:1},closedStages:0,remaining:10,loggedCrafts:0},
 {id:B,label:'Warrior',eligible:true,primary:false,levels:{scribing:1},closedStages:0,remaining:10-logged,loggedCrafts:logged}];
 const breakdown=chars.filter(c=>selected.includes(c.id)).map(c=>({character:c.id,required:c.remaining}));
 const req=breakdown.reduce((n,c)=>n+c.required,0);
 return {ready:true,account:'account-id',player:'Fixture',characters:chars,selected:[...selected],warnings:[],
 summary:{characters:selected.length,required:req,covered:7,needed:Math.max(req-7,0),outstanding:1},
 rows:[{key:K,name:'Gudgeon Oil',type:'MATERIAL',tier:1,breakdown,required:req,onHand:7,needed:Math.max(req-7,0),complete:req<=7,sharedBank:3,visibleInventory:2,visibleCharacterBank:1,visibleMisc:1,gameTotal:7}],
 detail:detail?{character:detail,primary:detail===A,stages:[{id:'scribing-1',profession:'Scribing',start:1,end:10,recipe:'Scroll',crafts:4,logged,closed:false,remaining:{[K]:4-logged},apiClosed:false,manualClosed:false}],ledger:logged?[{count:logged,stage:'scribing-1',id:'log1',time:1}]:[]}:null};
}
const ctx={document,window:{scrollTo(){}},view:'shopping',setView(v){currentView=v;if(page)page.hidden=true;},Intl,Date,console,
 setInterval(fn){tick=fn},confirm:()=>true,CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}},
 fetch:async(url,options)=>{
   let detail=new URL(url,'http://localhost').searchParams.get('character')||'';
   if(options?.method==='POST'){const v=JSON.parse(options.body);posted.push(v);detail=v.detail;if(v.action==='select')selected=v.selected;if(v.action==='log')logged=v.count;if(v.action==='undo')logged=0;}
   return {ok:true,json:async()=>packet(detail)};
 }
};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/account-sync.js'),'utf8'),ctx);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function button(dataset){const n=new Node();n.dataset=dataset;return n;}
function click(dataset){page.listeners.click({target:button(dataset)});}
function change(name,value){const n=page.querySelector('[data-wac="'+name+'"]');n.dataset.wac=name;n.value=value;page.listeners.change({target:n});}
(async()=>{
 controls.search??=new Node();controls.type??=new Node();controls.filter??=new Node();controls.type.value='all';controls.filter.value='all';
 ctx.setView('account');await settle();assert(!page.hidden);assert(controls.account.textContent.includes('2 selected'));
 assert(controls.items.innerHTML.includes('>20<'));
 click({wacExpand:K});assert(controls.items.innerHTML.includes('Required by character'));assert(controls.items.innerHTML.includes('Warrior'));assert(controls.items.innerHTML.includes('Shared account bank'));
 click({wacBeacon:K});assert.equal(events['wynn-account-beacon'].key,K);
 click({wac:'none'});click({wac:'apply'});await settle();assert.equal(posted.at(-1).selected.length,0);assert(controls.items.innerHTML.includes('Select characters'));
 click({wac:'all'});click({wac:'apply'});await settle();assert.equal(posted.at(-1).selected.length,2);
 change('detailSelect',B);await settle();assert(controls.detail.innerHTML.includes('Record crafts'));
 controls.craftCount??=new Node();controls.craftCount.value='2';click({wac:'log'});await settle();assert.equal(posted.at(-1).character,B);assert.equal(posted.at(-1).count,2);assert(controls.detail.innerHTML.includes('Undo'));
 click({wacUndo:'log1'});await settle();assert.equal(posted.at(-1).action,'undo');assert(!controls.detail.innerHTML.includes('Undo'));
 change('detailSelect',A);await settle();assert(controls.detail.innerHTML.includes('Open crafting tracker'));
 ctx.setView('shopping');assert(page.hidden);assert.equal(currentView,'shopping');
 console.log('Account UI mock: combined rows, expanded character breakdown, beacon event, selection, separate character log/undo, original tracker navigation passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
