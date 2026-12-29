'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const P='44444444-4444-4444-8444-444444444444',A='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222';
const controls={},posted=[],classes=new Set(),style={};let timer,clock=0;
class Node{
 constructor(){this.dataset={};this.children=[];this.hidden=false;this.value='';this.textContent='';this.listeners={};this.classList={add:c=>classes.add(c),remove:c=>classes.delete(c),contains:c=>classes.has(c)};this.style={setProperty:(k,v)=>style[k]=v,removeProperty:k=>delete style[k]};}
 append(...x){this.children.push(...x)}
 replaceChildren(...x){this.children=x;this.value=''}
 querySelector(s){const k=s.match(/data-wph="([^"]+)"/)?.[1];if(!k)return null;if(!controls[k]){controls[k]=new Node();if(k==='popover')controls[k].hidden=true;}return controls[k]}
 addEventListener(k,f){this.listeners[k]=f}setAttribute(k,v){this[k]=v}removeAttribute(k){delete this[k]}
 contains(x){return Object.values(controls).includes(x)}focus(){}
 click(){this.listeners.click?.()}
}
const top=new Node(),body=new Node();top.append({id:'importButton'},{id:'exportButton'});
const document={body,activeElement:null,querySelector:s=>s==='.top-actions'?top:null,getElementById:()=>null,createElement:()=>new Node(),addEventListener(){}};
const s={player:'Fixture',username:'Fixture',playerUuid:P,selectedCharacter:A,activeCharacter:A,characters:[{uuid:A,type:'MAGE',combatLevel:50,hasProfessions:true},{uuid:B,type:'ARCHER',combatLevel:40,hasProfessions:true}]};
const ctx={document,window:{scrollTo(){}},state:{professionSync:s,backgroundMedia:{active:false}},console,performance:{now:()=>clock},setInterval(fn,ms){assert.equal(ms,350);timer=fn},Option:class{constructor(text,value){this.text=text;this.value=value}},action:async v=>{posted.push(v);if(v.action==='profession_select')s.selectedCharacter=v.character;return true}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/profile-header.js'),'utf8'),ctx);
(async()=>{
 assert.equal(top.children.at(-1).id,'wph-profile');assert.equal(controls.name.textContent,'Fixture');
 assert.equal(controls.characterName.textContent,'Mage · Lv. 50');assert.equal(controls.icon.dataset.class,'mage');
 assert.equal(controls.base.src,'/api/profile-skin?uuid='+P);
 controls.base.listeners.load();assert(!controls.base.hidden);assert(controls.initials.hidden);
 controls.trigger.click();assert(!controls.popover.hidden);assert.equal(controls.trigger['aria-expanded'],'true');
 controls.character.value=B;controls.character.listeners.change();assert(!controls.select.disabled);controls.select.click();await new Promise(setImmediate);
 assert.equal(posted.at(-1).action,'profession_select');assert.equal(posted.at(-1).character,B);assert.equal(controls.characterName.textContent,'Archer · Lv. 40');
 controls.player.value='Another';controls.player.listeners.input();controls.connect.click();await new Promise(setImmediate);assert.equal(posted.at(-1).player,'Another');
 controls.close.click();assert(controls.popover.hidden);
 ctx.state.backgroundMedia={active:true,id:'a'.repeat(32),remainingMs:120000};timer();assert(classes.has('wph-background-active'));assert(style['--wph-background-image'].includes('/api/profile-background?id='));
 clock=120001;timer();assert(!classes.has('wph-background-active'));assert(!style['--wph-background-image']);
 console.log('Profile UI mock: header placement, skin, class, selection, username lookup and background expiry passed.');
})().catch(e=>{console.error(e);process.exitCode=1});
