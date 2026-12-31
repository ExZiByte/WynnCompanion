'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const controls={},events={},calls=[],beacons=[],cache={};let page,button,previousView='';
class Node{
  constructor(){this.dataset={};this.hidden=false;this._value='';this.innerHTML='';this.textContent='';this.listeners={};this.children=[];this.classList={remove(){},toggle(){}};}
  set value(v){this._value=String(v)}get value(){return this._value}
  append(...v){this.children.push(...v);}
  querySelector(s){const k=s.match(/data-wio="([^"]+)"/)?.[1];if(k)return controls[k]??=new Node();return null;}
  querySelectorAll(){return [];}
  addEventListener(k,v){this.listeners[k]=v;}
  closest(){return this.dataset.wioMeasure||this.dataset.wioLocate||this.dataset.wioChange||this.dataset.wioExclude||this.dataset.wioPlanAction?this:null;}
}
const main=new Node(),nav=new Node(),body=new Node(),bread=new Node(),other=new Node();
const doc={body,readyState:'interactive',querySelector:s=>s==='main'?main:s==='.sidebar nav'?nav:null,
  getElementById:id=>id==='ingredient-optimizer'?page??null:id==='breadcrumb'?bread:null,
  createElement(tag){const n=new Node();if(tag==='button')button=n;if(tag==='section')page=n;return n;},
  querySelectorAll:s=>s==='.view'?[page,other]:s==='.nav'?[button]:[],addEventListener(n,fn){events[n]=fn;}};
const packet={loaded:true,version:1,checked:Date.now(),data:[
 {key:'ingredient:dust',name:'Dust',internalName:'dust',tier:0,level:90,professions:['scribing'],sourceCount:1},
 {key:'ingredient:rare',name:'Rare',internalName:'rare',tier:3,level:90,professions:['scribing'],sourceCount:3},
 {key:'ingredient:later',name:'Later',internalName:'later',tier:3,level:95,professions:['scribing'],sourceCount:4}]};
const stage={id:'scribing-90',profession:'Scribing',recipe:'Scroll',start:90,end:100,crafts:30,logged:10,ingredients:[{key:'INGREDIENT:0:dust',name:'Dust'}],materials:[{name:'Paper',perCraft:4}],remaining:{'INGREDIENT:0:dust':80}};
const ctx={document:doc,window:{scrollTo(){},wynnOpenGatheringLocation:x=>beacons.push(x)},state:{stages:[stage],rows:[{type:'INGREDIENT',name:'Dust',key:'INGREDIENT:0:dust',remaining:100,have:50,live:{total:50}}],professionSync:{playerUuid:'account',selectedCharacter:'char1'},connection:{status:'live'},ingredientPlan:{owner:'char1',supported:true,undoStages:[]}},view:'shopping',setView(v){previousView=v;page.hidden=true;},Date,console,toast(){},setInterval(){},localStorage:{getItem:k=>cache[k]||null,setItem:(k,v)=>cache[k]=v},fetch:async (url,options)=>{calls.push(url);if(url==='/api/ingredient-plan'){const p=JSON.parse(options.body);calls.push(p);if(p.action==='preview')return {ok:true,json:async()=>({token:'preview-token',owner:'char1',craftsBefore:20,craftsAfter:p.crafts,changes:[{key:'INGREDIENT:0:rare',name:'Rare',type:'INGREDIENT',before:0,after:p.crafts*6,neededBefore:0,neededAfter:p.crafts*6,onHand:null}],warning:'Estimated'})};if(p.action==='apply'){assert.equal(p.token,'preview-token');return {ok:true,json:async()=>({...ctx.state,stages:[{...stage,remainingCrafts:p.crafts,substitution:{name:'Rare',key:'INGREDIENT:0:rare',slots:6,floor:95,estimateMode:'manual',trackingNote:'Registered'}}]})};}return {ok:false,json:async()=>({error:'Unexpected action'})};}return {ok:true,json:async()=>packet};}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/ingredient-optimizer.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
 events.DOMContentLoaded();controls.tier.value='all';controls.sort.value='stock';ctx.setView('ingredient-optimizer');await settle();
 assert.equal(calls[0],'/api/ingredients');assert(!page.hidden);assert.equal(controls.floor.value,'90');assert(controls.guide.innerHTML.includes('Eligible at chosen level'));assert(controls.results.innerHTML.includes('Dust'));assert(controls.results.innerHTML.includes('Rare'));assert(!controls.results.innerHTML.includes('Later'));
 assert(controls.results.innerHTML.includes('Unknown'));
 controls.floor.value='95';controls.floor.listeners.input();assert(controls.results.innerHTML.includes('Later'));
 const b=new Node();b.dataset.wioMeasure='ingredient:rare';page.listeners.click({target:b});assert(!controls.measurement.hidden);
 for(const [k,v] of Object.entries({sampleCrafts:10,sampleXP:10000,farmQty:60,farmMinutes:1,craftSeconds:3,materialSeconds:1,target:20000}))controls[k].value=v;
 controls.save.listeners.click();assert(controls.measureResult.textContent.includes('360,000'));assert(controls.measureResult.textContent.includes('20 crafts'));
 controls.sort.value='measured';controls.sort.listeners.change();assert(controls.results.innerHTML.includes('360,000'));
 assert(Object.values(cache)[0].includes('char1'));
 const loc=new Node();loc.dataset.wioLocate='ingredient:rare';page.listeners.click({target:loc});assert.equal(beacons[0].key,'ingredient:rare');
 controls.remove.listeners.click();assert(controls.measureResult.textContent.includes('No valid saved measurement'));
 const alt=new Node();alt.dataset.wioChange='ingredient:rare';page.listeners.click({target:alt});assert(!controls.substitution.hidden);controls.planMode.value='manual';controls.planCrafts.value='12';controls.planSlots.value='6';controls.sameCosts.checked=true;await controls.planPreview.listeners.click();assert(controls.planResult.innerHTML.includes('Shopping list preview'));assert(!controls.planApply.disabled);await controls.planApply.listeners.click();assert(controls.substitution.hidden);assert(controls.currentPlan.innerHTML.includes('Active substitution: Rare'));assert.equal(ctx.state.stages[0].remainingCrafts,12);
 const ex=new Node();ex.dataset.wioExclude='ingredient:later';page.listeners.click({target:ex});assert(!controls.results.innerHTML.includes('Later'));controls.showExcluded.checked=true;controls.showExcluded.listeners.change();assert(controls.results.innerHTML.includes('Later'));
 ctx.setView('shopping');assert(page.hidden);assert.equal(previousView,'shopping');
 console.log('Ingredient optimizer UI: stage context, eligibility, unknown stock, measurements, target estimate, beacon, and navigation passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
