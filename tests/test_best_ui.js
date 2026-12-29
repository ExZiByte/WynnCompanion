'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
class Node {
 constructor(tag,cls=''){this.tag=tag;this.className=cls;this.children=[];this.listeners={};this.value='';this.hidden=false;this.disabled=false;this.open=false;this.textContent='';this.classList={add(){},toggle(){}};}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=nodes;}
 addEventListener(event,fn){(this.listeners[event]??=[]).push(fn);}
 async fire(event){for(const fn of this.listeners[event]||[])await fn({target:this});}
 get firstElementChild(){return this.children[0];}
 querySelector(sel){if(sel==='.wnav-actions')return this.children.find(n=>n.className==='wnav-actions')||null;
  const id=sel.match(/data-n="([^"]+)"/)?.[1];
  return id?this.controls[id]??=(new Node('control')):null;
 }
 querySelectorAll(sel){return sel==='.wce-details:not([hidden])'?this.children:sel==='.wce-line'?this.children:[];}
 showModal(){this.open=true;}
 close(){this.open=false;this.fire('close');}
}
const body=new Node('body'),list=new Node('div'),panel=new Node('div'),line=new Node('div');
panel.id='wce-details-scribing-1';const name=new Node('span');name.textContent='Coastal Sand';line.append(name);panel.append(line);list.append(panel);
const stage={id:'scribing-1',ingredients:[{key:'INGREDIENT:0:coastal_sand',name:'Coastal Sand'}]};
const locs=[{x:200,y:64,z:0,label:'Dense site',nearbyCount:10,distance:200},
 {x:3,y:64,z:0,label:'Near site',nearbyCount:1,distance:3},
 {x:88,y:64,z:8,label:'Exact site',nearbyCount:4,distance:89}];
let payloads=[];
const doc={body,createElement:tag=>{const n=new Node(tag);if(tag==='dialog')n.controls={};return n;},getElementById:id=>id==='stageList'?list:null};
const ctx={document:doc,state:{stages:[stage]},MutationObserver:class{observe(){}},
  setTimeout:fn=>{fn();},Date,Intl,
  fetch:async(url,opts)=>{
    if(url.includes('/locations'))return {ok:true,json:async()=>({locations:locs,bestIndex:0,nearestIndex:1,total:3,densityRadius:48,verticalTolerance:16,densityMetric:'recorded drop locations',bridge:{status:'ready'}})};
    if(url.includes('/place')){payloads.push(JSON.parse(opts.body));return {ok:true,json:async()=>({requestId:'new'})};}
    return {ok:true,json:async()=>({requestId:'new',result:'placed',status:'ready',detail:'Beacon set'})};
  }
};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/navigation.js'),'utf8'),ctx);
(async()=>{
  const dialog=body.children[0],q=name=>dialog.querySelector('[data-n="'+name+'"]');
  const beacon=line.querySelector('.wnav-actions').children[1];await beacon.fire('click');
  assert.equal(q('place').textContent,'Place best beacon');
  assert.equal(q('results').children[0].children[0].checked,true);
  assert.equal(q('nearest').hidden,false);
  await q('place').fire('click');assert.equal(payloads.at(-1).x,200);
  await q('nearest').fire('click');assert.equal(payloads.at(-1).x,3);
  await q('results').children[2].children[0].fire('change');
  assert.equal(q('place').textContent,'Place selected beacon');
  assert.equal(q('best').hidden,false);
  await q('place').fire('click');assert.equal(payloads.at(-1).x,88);
  q('search').value='88, 64, 8';await q('search').fire('input');
  assert.equal(q('results').children.length,1);
  await q('best').fire('click');assert.equal(payloads.at(-1).x,200);
  console.log('Best default, closest action, exact selection, search and return-to-best passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
