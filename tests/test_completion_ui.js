'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const A='a', B='b', controls={},events={};
let page, navButton, tick, formerView='shopping', reads=0;
class Node {
  constructor(){this.dataset={};this.children=[];this.hidden=false;this.value='';this.innerHTML='';this.textContent='';this.listeners={};this.classList={add(){},remove(){},toggle(){}};}
  append(...x){this.children.push(...x);}
  querySelector(s){const k=s.match(/data-wct="([^"]+)"/)?.[1];return k?(controls[k]??=new Node()):null;}
  setAttribute(){}
  addEventListener(name,fn){this.listeners[name]=fn;}
  closest(){return this;}
}
const main=new Node(),nav=new Node(),bread=new Node(),body=new Node();
const doc={body,readyState:'interactive',
  querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='completion'?page??null:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='section')page=n;if(tag==='button')navButton=n;return n;},
  querySelectorAll:s=>s==='.view'?[page]:s==='.nav'?[navButton]:[],
  addEventListener(n, fn){events[n]=fn;}
};
let data={version:1,generation:0,player:'Fixture',status:'ready',available:true,checked:1000,error:'',
  username:'Fixture',selectedCharacter:A,activeCharacter:B,questTotal:303,
  catalogs:{quests:{data:[{name:'Taproot',level:50},{name:'A Journey Beyond',level:100},{name:'New Quest',level:104}]},dungeons:{data:[{name:'Decrepit Sewers'},{name:'Infested Pit'}]},raids:{data:[{name:'Nest of the Grootslangs'}]},timeTrials:{data:[{name:'Hazardous Hike'},{name:'Other Trial'}]}},

  characters:[{uuid:A,type:'MAGE',nickname:'Main <script>',combatLevel:100,quests:['Taproot','A Journey Beyond'],contentCompletion:123,discoveries:0,
    caves:2,worldEvents:4,lootruns:1,dungeons:{total:3,list:[{name:'Decrepit Sewers',count:3}]},
    raids:{total:0,list:[]},timeTrials:{total:1,list:[{name:'Hazardous Hike',medals:2,bestTime:98200}]}},
    {uuid:B,type:'WARRIOR',nickname:'Other',combatLevel:10,quests:[],discoveries:null,caves:null,raids:null}]};
const ctx={document:doc,window:{scrollTo(){}},view:'shopping',
  setView(v){formerView=v;if(page)page.hidden=true;},
  state:{completionTracker:data,professionSync:{selectedCharacter:A}},
  Date,console,Intl,setInterval(fn){tick=fn},
  fetch:async(url,opts)=>{assert.equal(url,'/api/completion');assert(!opts?.method);reads++;return {ok:true,json:async()=>data};}
};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/completion-tracker.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  // Defer initialization until every prior add-on has installed its view wrapper.
  assert(!page);let prior=ctx.setView;
  ctx.setView=function(v){prior(v);};events.DOMContentLoaded();
  assert(page.hidden);ctx.setView('completion');await settle();
  assert.equal(reads,1);assert(!page.hidden);assert.equal(controls.character.value,A);
  assert(controls.character.innerHTML.includes('&lt;script&gt;'));
  assert(controls.stats.innerHTML.includes('>123<'));
  assert(!controls.quests.innerHTML.includes('Taproot'));assert(controls.quests.innerHTML.includes('New Quest'));
  assert(controls['quest-progress'].innerHTML.includes('1 remaining'));
  assert(controls.dungeons.innerHTML.includes('Infested Pit'));assert(!controls.dungeons.innerHTML.includes('Decrepit Sewers'));
  assert(controls.timeTrials.innerHTML.includes('Other Trial'));
  controls.mode.value='completed';controls.mode.listeners.change();assert(controls.timeTrials.innerHTML.includes('1:38.200'));assert(controls.quests.innerHTML.includes('Taproot'));
  assert(controls.comparison.innerHTML.includes('Other'));
  controls.search.value='tap';controls.search.listeners.input();assert(!controls.quests.innerHTML.includes('A Journey Beyond'));
  controls.character.listeners.change({target:{value:B}});
  assert.equal(controls.character.value,B);assert(controls.quests.innerHTML.includes('No completed quests'));
  assert(controls.stats.innerHTML.includes('Unavailable'));
  assert.equal(ctx.state.professionSync.selectedCharacter,A);assert.equal(reads,1);
  tick();await settle();assert.equal(reads,1);
  data={...data,version:2,characters:[data.characters[0],{...data.characters[1],quests:['New Quest']}]};
  ctx.state={...ctx.state,completionTracker:data};tick();await settle();
  assert.equal(reads,2);assert.equal(controls.character.value,B);assert(controls.quests.innerHTML.includes('New Quest'));
  controls.mode.value='remaining';controls.mode.listeners.change();assert(!controls.quests.innerHTML.includes('New Quest'));assert(controls.quests.innerHTML.includes('Taproot'));
  data={...data,version:3,status:'error',available:false,error:'Access denied',characters:[]};
  ctx.state={...ctx.state,completionTracker:data};tick();await settle();
  assert(controls.content.hidden);assert(controls.status.textContent.includes('Access denied'));
  ctx.setView('account');assert.equal(formerView,'account');assert(page.hidden);
  tick();await settle();assert.equal(reads,3);
  console.log('Completion UI: deferred navigation, preserved crafting selection, named records, quest search, trial timing, zero/missing distinctions, sync-driven refresh, access error and hidden-view behavior passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
