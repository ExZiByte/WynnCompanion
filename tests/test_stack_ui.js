'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const lis={},winlis={},frames=new Map();let nextFrame=1,hit=null,observer=null;
class El{
  constructor(tag='DIV',matches=[]){this.tagName=tag;this.sel=new Set(matches);this.parentElement=null;this.children=[];this.childNodes=[];this.dataset={};this.attributes={};this.style={};this.hidden=false;this.textContent='';this.classes=new Set();this.classList={add:c=>this.classes.add(c),remove:c=>this.classes.delete(c)};this.offsetWidth=290;this.offsetHeight=110;this.handlers={};}
  append(...els){for(const e of els){e.parentElement=this;this.children.push(e);this.childNodes.push(e);}}
  closest(s){return this.matches(s)?this:this.parentElement?.closest(s)||null;}
  matches(s){return s.split(',').some(x=>this.sel.has(x));}
  contains(b){return b===this||this.children.some(c=>c.contains(b));}
  querySelector(s){for(const child of this.children){if(child.matches(s))return child;const found=child.querySelector(s);if(found)return found;}return null;}
  setAttribute(k,v){this.attributes[k]=String(v)}
  getAttribute(k){return this.attributes[k]??null}
  hasAttribute(k){return k in this.attributes}
  removeAttribute(k){delete this.attributes[k]}
  addEventListener(n,fn){this.handlers[n]=fn}
}
const body=new El('BODY'),main=new El('MAIN'),html=new El('HTML');html.append(body);body.append(main);
let doc={body,documentElement:html,querySelector:s=>s==='main'?main:null,createElement:t=>new El(t.toUpperCase()),elementFromPoint:()=>hit,addEventListener:(n,fn)=>lis[n]=fn,hidden:false};
const w={WynnStackSizes:{default:64,types:{},items:{'INGREDIENT:0:exception':16}},innerWidth:1000,innerHeight:700,
  requestAnimationFrame(fn){const id=nextFrame++;frames.set(id,fn);return id;},cancelAnimationFrame(id){frames.delete(id);},addEventListener:(n,f)=>winlis[n]=f};
const rowData={key:'MATERIAL:1:gudgeon_oil',remaining:1000,needed:872,have:128};
const ctx={document:doc,window:w,Intl,console,state:{rows:[rowData],stages:[]},MutationObserver:class{constructor(fn){observer=fn}observe(){} }};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/stack-tooltip.js'),'utf8'),ctx);
const api=w.WynnStackTooltip,k=rowData.key;
assert.equal(api.calc(k,64),null);
assert.equal(api.calc(k,65).estimate,'1¼ stacks');
assert.equal(api.calc(k,1000).estimate,'15¾ stacks');
assert.equal(api.calc(k,1000).exact,'15 full stacks + 40 items');
assert.equal(api.calc(k,1000).slots,16);
assert.equal(api.calc(k,128).estimate,'2 stacks');
assert.equal(api.calc(k,128).rounded,false);
assert.equal(api.calc(k,112).estimate,'1¾ stacks');
assert.equal(api.calc('INGREDIENT:0:exception',17).estimate,'1¼ stacks');
assert.equal(api.calc(k,-1),null);
function frame(){for(const [i,f] of [...frames]){frames.delete(i);f();}}
function move(el){hit=el;lis.pointermove({clientX:120,clientY:120,pointerType:'mouse'});frame();}
function tip(){return body.children.find(x=>x.id==='wst-tooltip')}
function label(i){return tip().children[i].textContent;}
function shop(){const r=new El('DIV',['#shoppingList [data-row]','[data-row]']);r.dataset.row=k;main.append(r);const req=new El('DIV',['.required']);req.setAttribute('title','Original requirement 1,100');r.append(req);const need=new El('DIV',['.remain']);r.append(need);const owned=new El('DIV',['.owned']);const input=new El('INPUT',['.owned input']);input.value='128';owned.append(input);r.append(owned);return {r,req,need,input};}
let a=shop();move(a.req);assert(!tip().hidden);assert.equal(label(1),'15¾ stacks');assert.equal(label(2),'15 full stacks + 40 items');assert.equal(label(4),'Original requirement 1,100');assert(!a.req.hasAttribute('title'));
move(a.need);assert.equal(label(1),'13¾ stacks');assert.equal(a.req.getAttribute('title'),'Original requirement 1,100');
move(a.input);assert.equal(label(1),'2 stacks');
// Redraw replaces the DOM at the stationary pointer and changes the state.
rowData.remaining=1050;move(a.req);const b=shop();hit=b.req;observer();frame();
assert.equal(label(1),'16½ stacks');assert.equal(label(2),'16 full stacks + 26 items');assert(b.req.classes.has('wst-hover'));assert(!a.req.classes.has('wst-hover'));
rowData.remaining=64;observer();frame();assert(tip().hidden);assert.equal(b.req.getAttribute('title'),'Original requirement 1,100');
rowData.remaining=1000;observer();frame();assert(!tip().hidden);
const acc=new El('BUTTON',['.wac-item-row[data-wac-expand]']);acc.dataset.wacExpand=k;
const cells=[0,1,2,3].map(()=>new El('SPAN'));acc.append(...cells);main.append(acc);
api.setAccountReport({rows:[{key:k,required:1000,onHand:128,needed:872}]});move(cells[1]);assert.equal(label(1),'15¾ stacks');move(cells[3]);assert.equal(label(1),'13¾ stacks');move(cells[0]);assert(tip().hidden);
// No account hook fallback: formatted DOM numbers are still usable.
api.setAccountReport(null);cells[1].childNodes=[{nodeType:3,textContent:'1,000'}];move(cells[1]);assert.equal(label(1),'15¾ stacks');
const stat=new El('DIV',['.stat']),strong=new El('STRONG',['.stat > strong']),lab=new El('DIV',['.label']);lab.textContent='Remaining requirements';stat.append(lab,strong);main.append(stat);ctx.state.rows.push({key:'INGREDIENT:0:exception',remaining:17});move(strong);
assert.equal(label(1),'18 inventory slots');assert.equal(label(2),'16 full stacks + 2 partial stacks');
html.handlers.pointerleave();assert(tip().hidden);
console.log('Stack popup: quarter rounding, exact modulus, overrides, shopping and account hover, DOM replacement, summary slots, original title restoration and hide passed.');
