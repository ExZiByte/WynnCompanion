'use strict';
const fs=require('fs'), vm=require('vm'), path=require('path'), assert=require('assert');
const listeners={}, microtasks=[];
let doc;
class Node {
  constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.parentNode=null;this.dataset={};this.attrs={};this.id='';this.hidden=false;this.textContent='';this.className='';this.classes=new Set();
    this.classList={add:c=>this.classes.add(c),toggle:(c,on)=>on?this.classes.add(c):this.classes.delete(c)};}
  append(...children){for(const child of children){this.children.push(child);child.parentNode=this;}}
  replaceChildren(...children){for(const child of this.children)child.parentNode=null;this.children=[];this.append(...children);}
  get nextElementSibling(){const siblings=this.parentNode?.children||[];return siblings[siblings.indexOf(this)+1]||null;}
  after(other){const siblings=this.parentNode.children;siblings.splice(siblings.indexOf(this)+1,0,other);other.parentNode=this.parentNode;}
  setAttribute(k,v){this.attrs[k]=v;}
  closest(selector){if(selector==='#stageList [data-stage]')return this.dataset.stage && this.parentNode ? this : this.parentNode?.closest(selector)||null;
    if(selector==='button,input,select,a')return ['BUTTON','INPUT','SELECT','A'].includes(this.tagName)?this:null;
    return null;}
  querySelectorAll(selector){return selector.includes('[data-stage]')?this.children.filter(n=>n.dataset.stage):[];}
  get text(){return [this.textContent,...this.children.map(c=>c.text)].join(' ');}
  focus(){doc.activeElement=this;}
}
const list=new Node('div'), body=new Node('body');body.append(list);list.id='stageList';
doc={activeElement:body,createElement:tag=>new Node(tag),getElementById:id=>id==='stageList'?list:null,
  querySelectorAll:s=>list.querySelectorAll(s),addEventListener:(e,fn)=>(listeners[e]??=[]).push(fn)};
const s1={id:'scribing-1',profession:'Scribing',start:1,end:10,crafts:4,logged:0,closed:false,
  materials:[{key:'oil',name:'Gudgeon Oil'},{key:'paper',name:'Oak Paper'}],
  ingredients:[{key:'sand',name:'Coastal Sand'},{key:'water',name:'Fresh Water'}],
  remaining:{oil:4,paper:4,sand:12,water:12}};
const s2={id:'scribing-10',profession:'Scribing',start:10,end:20,crafts:7,logged:0,closed:false,
  materials:[{key:'trout',name:'Trout Oil'}],ingredients:[{key:'ash',name:'Bone Ash'}],remaining:{trout:14,ash:24}};
const ctx={document:doc,Intl,state:{stages:[s1,s2]},queueMicrotask:fn=>microtasks.push(fn)};
ctx.renderCrafting=()=>{
  doc.activeElement=body;
  const rows=ctx.state.stages.map(stage=>{const row=new Node('div');row.dataset.stage=stage.id;return row;});
  list.replaceChildren(...rows);
};
vm.createContext(ctx);
ctx.renderCrafting();
vm.runInContext(fs.readFileSync(path.join(__dirname,'../craft-expand.js'),'utf8'),ctx);
function row(id){return list.children.find(n=>n.dataset.stage===id);}
function panel(id){return row(id).nextElementSibling;}
function click(id){
  const target=row(id);target.focus();
  for(const listener of listeners.click)listener({target});
  ctx.renderCrafting(); // original app selects the stage and redraws
  while(microtasks.length)microtasks.shift()();
}
assert(panel(s1.id).hidden);
assert.equal(row(s1.id).attrs['aria-expanded'],'false');
click(s1.id);
assert(!panel(s1.id).hidden);
assert.equal(row(s1.id).attrs['aria-expanded'],'true');
assert.equal(doc.activeElement,row(s1.id),'keyboard focus survives redraw');
assert(panel(s1.id).text.includes('4 estimated crafts remaining'));
assert(panel(s1.id).text.includes('Coastal Sand 12'));
assert(panel(s1.id).text.includes('Fresh Water 12'));
click(s2.id);
assert(!panel(s1.id).hidden && !panel(s2.id).hidden,'multiple drops remain expanded');
s1.logged=1;s1.remaining={oil:3,paper:3,sand:6,water:12};ctx.renderCrafting();
assert(!panel(s1.id).hidden);
assert(panel(s1.id).text.includes('3 estimated crafts remaining'));
assert(panel(s1.id).text.includes('Coastal Sand 6'));
assert(panel(s1.id).text.includes('Fresh Water 12'));
s1.closed=true;s1.apiClosed=true;ctx.renderCrafting();
assert(panel(s1.id).text.includes('Completed by profession sync'));
assert(panel(s1.id).text.includes('No remaining planned inputs'));
click(s1.id);
assert(panel(s1.id).hidden);
assert(!panel(s2.id).hidden);
assert.equal(list.children.length,4,'one details panel per stage after repeated refreshes');
console.log('Expandable details: toggles, multiple brackets, redraw persistence, counts, closure and focus passed.');
