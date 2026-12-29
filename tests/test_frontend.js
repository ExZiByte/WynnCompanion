'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const root=path.dirname(__dirname);
const nodes={};
function node(id){return nodes[id]??=( {value:id==='typeFilter'?'all':id==='sortFilter'?'name':'',innerHTML:'',textContent:'',hidden:false,classList:{toggle(){},},setAttribute(){}})}
const ctx={document:{getElementById:node,addEventListener(){},querySelectorAll(){return[]}},window:{},Intl,console,fetch:async()=>new Promise(()=>{}),setInterval(){},setTimeout(){},clearTimeout(){}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(root,'web/app.js'),'utf8'),ctx);
vm.runInContext(`state={rows:[
{key:'MATERIAL:1:a',id:'a',name:'Acquired',type:'MATERIAL',tier:1,remaining:10,base:10,removed:0,have:10,needed:0,complete:true,manual:true,live:null},
{key:'MATERIAL:1:b',id:'b',name:'Still Needed',type:'MATERIAL',tier:1,remaining:10,base:10,removed:0,have:4,needed:6,complete:false,manual:false,live:null}
],connection:{status:'offline'}};renderShopping();`,ctx);
const html=nodes.shoppingList.innerHTML;
assert(html.indexOf('Still Needed')<html.indexOf('Acquired'),'Completed row must be below outstanding');
assert(html.includes('item-row complete'));
vm.runInContext("filter='completed';renderShopping()",ctx);
assert(!nodes.shoppingList.innerHTML.includes('Still Needed'));
assert(nodes.shoppingList.innerHTML.includes('Acquired'));
console.log('Frontend list demotion and completed filter render checks passed.');
