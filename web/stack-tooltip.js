/* Wynn Companion 0.2.9: visible, refresh-safe stack calculator. */
(() => {
  'use strict';
  const config = window.WynnStackSizes || {default:64,types:{},items:{}};
  const nf = new Intl.NumberFormat(), fmt = n => nf.format(n);
  const valid = n => Number.isSafeInteger(n) && n >= 1 && n <= 99;
  const whole = n => Number.isSafeInteger(n) && n >= 0;
  function size(key) {
    const exact = config.items?.[key], type = config.types?.[String(key).split(':',1)[0]];
    return valid(exact) ? exact : valid(type) ? type : valid(config.default) ? config.default : 64;
  }
  function calc(key, qty) {
    const max = size(key);
    if (!whole(qty) || qty <= max) return null;
    const full = Math.floor(qty/max), rem = qty%max, slots = full+Number(rem>0);
    // Integer arithmetic: ceil(qty / max * 4) quarters.
    const quarters = Math.ceil(qty*4/max), roundedWhole = Math.floor(quarters/4);
    const fraction = ['', '¼', '½', '¾'][quarters%4];
    const estimate = (roundedWhole ? fmt(roundedWhole) : '')+fraction;
    return {
      estimate: estimate+' stack'+(quarters===4?'':'s'),
      exact: fmt(full)+' full stack'+(full===1?'':'s')+(rem?' + '+fmt(rem)+' item'+(rem===1?'':'s'):''),
      detail: fmt(max)+' per stack · '+fmt(slots)+' slot'+(slots===1?'':'s'),
      rounded: quarters*max!==qty*4,
      full, rem, slots, max
    };
  }
  function aggregate(rows, property) {
    if (!Array.isArray(rows)||!rows.length)return null;
    let total=0,full=0,partial=0;
    for(const row of rows){
      const q=row[property];if(!whole(q))return null;
      const max=size(row.key);total+=q;full+=Math.floor(q/max);partial+=Number(q%max>0);
    }
    if(total<=64)return null;
    return {estimate:fmt(full+partial)+' inventory slots',
      exact:fmt(full)+' full stack'+(full===1?'':'s')+' + '+fmt(partial)+' partial stack'+(partial===1?'':'s'),
      detail:'Calculated separately for each item type',rounded:false};
  }
  const stateNow = () => typeof state!=='undefined' ? state : null;
  let account=null;
  // Account report is provided by the existing Account plan request. Fallback
  // parses a displayed integer if the account script is locally customized.
  function parseInteger(el){
    if(!el)return null;
    const text = el.tagName==='INPUT' ? el.value : [...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim();
    if(!text)return null;
    const digits = [...Array(10)].map((_,i)=>nf.format(i));
    const normalized = [...text].filter(c=>digits.includes(c)||/[0-9]/.test(c)).map(c=>digits.includes(c)?digits.indexOf(c):c).join('');
    if(!normalized || [...text].some(c=>!digits.includes(c)&&!/[0-9\s,.'’\u00a0\u202f\u066c]/.test(c)))return null;
    const n=Number(normalized);
    return whole(n)?n:null;
  }
  const ownedValue=(el)=>el?.value!==''&&whole(Number(el?.value))?Number(el.value):null;
  const make=(target,key,qty,label,extra='')=>target?{target,label,extra,result:calc(key,qty)}:null;
  function getRow(rows,key){return Array.isArray(rows)?rows.find(x=>x.key===key):null;}
  function resolve(hit){
    if(!hit?.closest)return null;
    const s=stateNow();
    const shop=hit.closest('#shoppingList [data-row]');
    if(shop){
      const key=shop.dataset.row, row=getRow(s?.rows,key);
      const req=hit.closest('.required'), need=hit.closest('.remain'), owned=hit.closest('.owned input');
      if(req)return make(req,key,row?.remaining??parseInteger(req),'Required',req.getAttribute('title')||'');
      if(need)return make(need,key,row?.needed??parseInteger(need),'To acquire');
      if(owned)return make(owned,key,ownedValue(owned),'On hand',owned.closest('.owned')?.getAttribute('title')||'');
      return null;
    }
    const accountRow=hit.closest('.wac-item-row[data-wac-expand]');
    if(accountRow){
      const key=accountRow.dataset.wacExpand, entry=getRow(account?.rows,key), cells=accountRow.children;
      for(let i=1;i<=3;i++)if(cells[i]?.contains(hit)){
        const field=['','required','onHand','needed'][i], label=['','Required','On hand','To gather'][i];
        return make(cells[i],key,entry?.[field]??parseInteger(cells[i]),label);
      }
      return null;
    }
    const item=hit.closest('.wac-item');
    if(item){
      const row=item.querySelector('[data-wac-expand]'), key=row?.dataset.wacExpand;
      const strong=hit.closest('.wac-line strong'), input=hit.closest('input[data-wac-stock]');
      if(strong&&key)return make(strong,key,parseInteger(strong),strong.closest('.wac-line')?.querySelector('span')?.textContent||'Quantity');
      if(input&&key)return make(input,key,ownedValue(input),'On hand');
      return null;
    }
    const craft=hit.closest('.wce-line strong');
    if(craft){
      const panel=craft.closest('.wce-details'), stage=s?.stages?.find(x=>'wce-details-'+x.id===panel?.id);
      const name=craft.closest('.wce-line')?.querySelector('span')?.textContent;
      const item=[...(stage?.materials||[]),...(stage?.ingredients||[])].find(x=>x.name===name);
      if(item)return make(craft,item.key,stage.remaining[item.key],'Required');
    }
    const bracket=hit.closest('.wac-stage .wac-line strong');
    if(bracket){
      const name=bracket.closest('.wac-line')?.querySelector('span')?.textContent;
      const stageId=bracket.closest('[data-wac="detail"]')?.querySelector('[data-wac="stage"]')?.value;
      const stage=account?.detail?.stages?.find(x=>x.id===stageId);
      const key=Object.keys(stage?.remaining||{}).find(k=>(getRow(account?.rows,k)?.name||k)===name);
      if(key)return make(bracket,key,stage.remaining[key],'Required');
    }
    // The large dashboard totals contain different items. Do not divide the
    // sum by one stack size: every item consumes its own partial slot.
    const stat=hit.closest('.stat > strong');
    if(stat){
      const label=stat.parentElement?.querySelector('.label')?.textContent?.trim();
      const inAccount=!!stat.closest('#account');
      const property=label==='Still to acquire'?'needed':label==='Remaining requirements'?'remaining':label==='Remaining inputs'?'required':null;
      if(property)return {target:stat,label,result:aggregate(inAccount?account?.rows:s?.rows,property)};
    }
    return null;
  }
  let point=null, frame=null, tip=null, decorated=null, suppressed=[], last='';
  function createTip(){
    if(tip)return tip;
    tip=document.createElement('div');tip.id='wst-tooltip';tip.className='wst-tooltip';tip.setAttribute('role','tooltip');tip.hidden=true;
    for(const cls of ['wst-label','wst-estimate','wst-exact','wst-detail','wst-extra']){
      const child=document.createElement('div');child.className=cls;tip.append(child);
    }
    document.body.append(tip);return tip;
  }
  function restore(){
    if(decorated){decorated.classList.remove('wst-hover');if(decorated.getAttribute('aria-describedby')==='wst-tooltip')decorated.removeAttribute('aria-describedby');decorated=null;}
    for(const [el,title] of suppressed)if(!el.hasAttribute('title'))el.setAttribute('title',title);
    suppressed=[];
  }
  function hide(){restore();if(tip)tip.hidden=true;last='';}
  function show(data){
    const box=createTip(), target=data.target, r=data.result;
    if(target!==decorated){
      restore();decorated=target;target.classList.add('wst-hover');
      if(!target.hasAttribute('aria-describedby'))target.setAttribute('aria-describedby','wst-tooltip');
      // Temporarily suppress any native title which would cover our popup.
      for(let n=target;n&&n!==document.body;n=n.parentElement){
        if(n.hasAttribute('title')){suppressed.push([n,n.getAttribute('title')]);n.removeAttribute('title');}
        if(n.matches('[data-row],.wac-item,.wce-line,.stat'))break;
      }
    }
    const extra=data.extra||suppressed.map(v=>v[1]).filter(Boolean).join(' · ');
    const texts=[data.label||'Stack calculator',r.estimate,r.exact,r.detail+(r.rounded?' · rounded up to nearest ¼':''),extra];
    const signature=JSON.stringify(texts);
    if(last!==signature){for(let i=0;i<texts.length;i++){box.children[i].textContent=texts[i];box.children[i].hidden=!texts[i];}last=signature;}
    box.hidden=false;
    const x=point.x,y=point.y,w=box.offsetWidth,h=box.offsetHeight;
    box.style.left=Math.max(6,Math.min(x+14,window.innerWidth-w-8))+'px';
    box.style.top=Math.max(6,Math.min(y+18>window.innerHeight-h-8?y-h-12:y+18,window.innerHeight-h-8))+'px';
  }
  function update(){
    frame=null;
    if(!point){hide();return;}
    try{
      const hit=document.elementFromPoint(point.x,point.y);
      const data=resolve(hit);
      if(data?.result)show(data);else hide();
    }catch(e){hide();}
  }
  function schedule(){if(point&&frame===null)frame=window.requestAnimationFrame(update);}
  function move(e){
    if(e.pointerType==='touch')return;
    point={x:e.clientX,y:e.clientY};schedule();
  }
  function leave(){point=null;if(frame!==null){window.cancelAnimationFrame(frame);frame=null;}hide();}
  window.WynnStackTooltip=Object.freeze({size,calc,aggregate,setAccountReport(r){account=r;schedule();}});
  // Independent of a specific HTML string, and no timer or fetch. When the
  // dashboard replaces a hovered row, re-hit-test stationary pointer coords.
  document.addEventListener('pointerover',move,{passive:true});
  document.addEventListener('pointermove',move,{passive:true});
  document.addEventListener('pointerout',e=>{
    if(!e.relatedTarget&&(e.clientX<0||e.clientY<0||e.clientX>=window.innerWidth||e.clientY>=window.innerHeight))leave();
    else schedule();
  },{passive:true});
  document.documentElement.addEventListener('pointerleave',leave,{passive:true});
  document.addEventListener('scroll',schedule,true);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)leave();});
  window.addEventListener('resize',schedule);
  window.addEventListener('blur',leave);
  if(typeof MutationObserver==='function'){
    const main=document.querySelector('main');
    if(main)new MutationObserver(schedule).observe(main,{childList:true,subtree:true,characterData:true});
  }
})();
