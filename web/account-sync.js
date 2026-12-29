/* Account planner: separate view, original character tracker unchanged. */
(() => {
  'use strict';
  if (typeof setView !== 'function' || document.getElementById('account')) return;
  const main=document.querySelector('main'), nav=document.querySelector('.sidebar nav');
  if (!main || !nav) return;
  const num=new Intl.NumberFormat();
  const fmt=n=>num.format(n||0);
  const h=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
  const navButton=document.createElement('button');
  navButton.className='nav';navButton.dataset.view='account';
  navButton.innerHTML='<span class="nav-icon">▦</span> Account plan <span class="nav-count" data-wac="navcount" hidden>0</span>';
  nav.append(navButton);
  const page=document.createElement('section');page.id='account';page.className='view wac';page.hidden=true;
  page.innerHTML=`
    <div class="page-heading"><div><h1>Account plan</h1><p>Crafting professions · all recipes through level 117</p></div><button type="button" class="button secondary" data-wac="jump-progress">Character progress ↓</button></div>
    <div class="notice wac-message" data-wac="message" hidden></div>
    <section class="list-panel wac-panel">
      <div class="wac-heading"><div><h2>Characters to include</h2><p data-wac="account">Connect your player in Settings.</p></div><div class="button-row"><button type="button" class="button secondary small" data-wac="all">Select all</button><button type="button" class="button secondary small" data-wac="none">Clear</button><button type="button" class="button primary small" data-wac="apply">Apply selection</button></div></div>
      <div class="wac-characters" data-wac="characters"></div>
    </section>
    <div class="stat-grid" data-wac="stats"></div>
    <div class="notice" data-wac="warning" hidden></div>
    <section class="list-panel wac-panel">
      <div class="wac-heading"><div><h2>Combined shopping list</h2><p>Stock from one visible game snapshot, counted once. Expand a row for each character's requirement.</p></div>
        <div class="wac-filters"><input type="search" class="textfield" data-wac="search" placeholder="Search items" aria-label="Search account materials"><select data-wac="type" aria-label="Item type"><option value="all">All types</option><option value="MATERIAL">Materials</option><option value="INGREDIENT">Ingredients</option></select><select data-wac="filter" aria-label="Completion filter"><option value="all">All items</option><option value="outstanding">Outstanding</option><option value="completed">Completed</option></select></div>
      </div>
      <div data-wac="items"></div>
    </section>
    <section class="list-panel wac-panel" id="wac-progress">
      <div class="wac-heading"><div><h2>Character progress</h2><p>Separate progress and craft logs for each character.</p></div><select data-wac="detailSelect" aria-label="Character progress"></select></div>
      <div data-wac="detail"></div>
    </section>`;
  main.append(page);
  const q=name=>page.querySelector('[data-wac="'+name+'"]');
  let report=null, signature='', fetching=false, mutating=false, serial=0;
  let selectedDraft=new Set(),dirty=false,detail='',profession='',stageId='';
  let loadedAccount='',openRows=new Set(),completedOpen=false;
  let draft={count:1,ingredient:'',slots:6,stage:''};
  const isOpen=()=>!page.hidden;
  function flash(s,bad=true) {
    const el=q('message');el.textContent=s;el.hidden=!s;el.classList.toggle('estimate',!bad);
  }
  function accept(r,force=false) {
    if (loadedAccount!==(r.account||'')) {
      loadedAccount=r.account||'';dirty=false;selectedDraft=new Set();openRows.clear();detail='';profession='';stageId='';draft.stage='';
    }
    if (!dirty) selectedDraft=new Set(r.selected||[]);
    report=r;
    if (detail && !r.characters?.some(c=>c.id===detail&&c.eligible)) {detail='';stageId='';draft.stage='';}
    const key=JSON.stringify(r);
    if (force || key!==signature) {
      if (!force && page.contains(document.activeElement) && ['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)) return;
      signature=key;draw();
    }
  }
  async function load(force=false) {
    if (!isOpen()||fetching||mutating)return;
    const seq=serial,target=detail;fetching=true;
    try {
      const r=await fetch('/api/account'+(target?'?character='+encodeURIComponent(target):''),{cache:'no-store'});
      const d=await r.json();if(!r.ok)throw new Error(d.error||'Account view unavailable.');
      if(seq===serial&&target===detail&&isOpen())accept(d,force);
    } catch(e) {if (seq===serial&&isOpen())flash(e.message);}
    finally {fetching=false;if(target!==detail&&isOpen())load(true);}
  }
  async function act(action) {
    if (mutating || !report?.ready)return;
    mutating=true;serial++;flash('');
    try {
      const r=await fetch('/api/account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...action,account:report.account,detail})});
      const d=await r.json();if(!r.ok)throw new Error(d.error||'Account action failed.');
      if(action.action==='select')dirty=false;
      accept(d,true);
    } catch(e) {flash(e.message);}
    finally {mutating=false;load();}
  }
  function drawCharacters() {
    const chars=report?.characters||[];
    q('account').textContent=report?.ready?(report.player+' · '+fmt(report.selected.length)+' selected'):'Connect a player with public profession levels in Settings.';
    q('characters').innerHTML=chars.length?chars.map(c=>`<label class="wac-char ${selectedDraft.has(c.id)?'chosen':''}"><input type="checkbox" data-wac-character="${h(c.id)}" ${selectedDraft.has(c.id)?'checked':''} ${c.eligible?'':'disabled'}><span><strong>${h(c.label)}</strong><small>${c.eligible?fmt(c.remaining)+' inputs remaining · '+c.closedStages+'/120 brackets': 'No public crafting data'}${c.primary?' · Main tracker':''}${c.active?' · Last active':''}</small></span></label>`).join(''):
      '<div class="empty-state">No characters loaded.</div>';
    q('apply').disabled=!dirty||!report?.ready;
    q('all').disabled=q('none').disabled=!report?.ready;
  }
  function draw() {
    drawCharacters();
    const s=report?.summary||{};
    q('stats').innerHTML=report?.ready?[['Characters',s.characters],['Remaining inputs',s.required],['Covered by stock',s.covered],['Still to acquire',s.needed]].map((x,i)=>`<div class="stat"><div class="label">${h(x[0])}</div><strong class="${i===3?'warning':''}">${fmt(x[1])}</strong></div>`).join(''):'';
    const warnings=report?.warnings||[];
    q('warning').textContent=warnings.join(' ');q('warning').hidden=!warnings.length;
    const count=navButton.querySelector('[data-wac="navcount"]');
    count.hidden=!report?.ready;count.textContent=fmt(s.outstanding);
    drawItems();drawDetail();
  }
  function rowHTML(x) {
    const opened=openRows.has(x.key),selected=report.selected;
    const per=new Map(x.breakdown.map(v=>[v.character,v.required]));
    const chars=new Map(report.characters.map(c=>[c.id,c.label]));
    const label=x.type==='MATERIAL'?'Material · T'+x.tier:'Ingredient';
    const breakdown=selected.map(cid=>`<div class="wac-line"><span>${h(chars.get(cid)||cid)}</span><strong>${fmt(per.get(cid)||0)}</strong></div>`).join('');
    return `<div class="wac-item ${x.complete?'wac-done':''}">
      <button type="button" class="wac-item-row" data-wac-expand="${h(x.key)}" aria-expanded="${opened}">
        <span class="wac-item-title"><span class="wac-chevron">${opened?'▾':'▸'}</span><span><strong>${h(x.name)}</strong><small>${label}</small></span></span>
        <span>${fmt(x.required)}</span><span>${fmt(x.onHand)}${x.manual?' <small>Manual</small>':''}</span>
        <span class="${x.needed?'warning':''}">${x.needed?fmt(x.needed):'✓'}</span>
      </button>
      ${opened?`<div class="wac-breakdown"><div><h3>Required by character</h3>${breakdown||'No selected characters.'}</div>
      <div><h3>Visible stock (one snapshot)</h3>
        <div class="wac-line"><span>Shared account bank</span><strong>${fmt(x.sharedBank)}</strong></div>
        <div class="wac-line"><span>Visible inventory</span><strong>${fmt(x.visibleInventory)}</strong></div>
        <div class="wac-line"><span>Visible character bank</span><strong>${fmt(x.visibleCharacterBank)}</strong></div>
        <div class="wac-line"><span>Other visible stock</span><strong>${fmt(x.visibleMisc)}</strong></div>
        <div class="wac-line"><span>Game total</span><strong>${fmt(x.gameTotal)}</strong></div>
        <label class="wac-stock-label">Manual account total (replaces game count)<input type="number" min="0" max="2000000000" step="1" data-wac-stock="${h(x.key)}" value="${x.onHand}"></label>
        <div class="button-row"><button type="button" class="button secondary small" data-wac-save-stock="${h(x.key)}">Set total</button>${x.manual?`<button type="button" class="button secondary small" data-wac-live-stock="${h(x.key)}">Use game count</button>`:''}</div>
        <small class="wac-muted">Manual stock is user-maintained; hidden character inventories are not automatically available.</small>
        <div class="button-row"><a class="wnav-link" href="https://wynncraft.wiki.gg/wiki/Special:Search?search=${h(encodeURIComponent(x.name))}" target="_blank" rel="noopener noreferrer">Open in Wiki</a>${document.documentElement.dataset.wynnAccountBeacon==='true'?`<button type="button" class="wnav-beacon" data-wac-beacon="${h(x.key)}">Place Beacon</button>`:''}</div>
      </div></div>`:''}
    </div>`;
  }
  function drawItems() {
    if (!report?.ready||!report.selected.length) {q('items').innerHTML='<div class="empty-state">Select characters and apply the selection to calculate requirements.</div>';return;}
    const query=q('search').value.trim().toLowerCase(),type=q('type').value,filter=q('filter').value;
    const rows=report.rows.filter(x=>(!query||x.name.toLowerCase().includes(query)||x.key.toLowerCase().includes(query))&&(type==='all'||x.type===type));
    const pending=rows.filter(x=>!x.complete).sort((a,b)=>b.needed-a.needed||a.name.localeCompare(b.name));
    const complete=rows.filter(x=>x.complete);
    let html='<div class="wac-columns"><span>Item</span><span>Required</span><span>On hand</span><span>To gather</span></div>';
    if(filter!=='completed')html+='<div class="group-heading">Outstanding · '+fmt(pending.length)+'</div>'+(pending.map(rowHTML).join('')||'<div class="empty-state">No outstanding items.</div>');
    if(filter!=='outstanding')html+=`<button type="button" class="group-toggle" data-wac="completed" aria-expanded="${completedOpen||filter==='completed'}">✓ Completed · ${fmt(complete.length)} <span class="chev">${completedOpen?'▴':'▾'}</span></button>`+((completedOpen||filter==='completed')?(complete.map(rowHTML).join('')||'<div class="empty-state">No completed items.</div>'):'');
    q('items').innerHTML=html;
  }
  function drawDetail() {
    const chars=(report?.characters||[]).filter(c=>c.eligible);
    q('detailSelect').innerHTML='<option value="">Choose a character</option>'+chars.map(c=>`<option value="${h(c.id)}" ${c.id===detail?'selected':''}>${h(c.label)}</option>`).join('');
    const d=report?.detail,c=chars.find(x=>x.id===detail);
    if (!c) {q('detail').innerHTML='<div class="empty-state">Choose a character to see individual requirements and crafting progress.</div>';return;}
    if (!d||d.character!==detail) {q('detail').innerHTML='<div class="empty-state">Loading character progress…</div>';return;}
    const profs=[...new Set(d.stages.map(s=>s.profession))];
    if(!profs.includes(profession))profession=profs[0];
    const stages=d.stages.filter(s=>s.profession===profession);
    if(!stages.some(s=>s.id===stageId))stageId=(stages.find(s=>!s.closed)||stages[0])?.id||'';
    const stage=stages.find(s=>s.id===stageId);
    const levels=profs.map(name=>`<div class="wac-level"><span>${h(name)}</span><strong>${c.levels[name.toLowerCase()]?'Lv. '+c.levels[name.toLowerCase()]:'—'}</strong></div>`).join('');
    const rows=(report?.rows||[]);
    const stageInputs=stage?Object.entries(stage.remaining).map(([key,n])=>`<div class="wac-line"><span>${h(rows.find(x=>x.key===key)?.name||key)}</span><strong>${fmt(n)}</strong></div>`).join(''):'';
    const ingredients=stage?Object.keys(stage.remaining).filter(k=>k.startsWith('INGREDIENT:')):[];
    if(stage&&draft.stage!==stage.id){draft={stage:stage.id,count:1,slots:ingredients.length?6:0,ingredient:ingredients[0]||''};}
    q('detail').innerHTML=`<div class="wac-levels">${levels}</div>
      <p class="wac-muted">${fmt(c.remaining)} inputs remaining · ${c.closedStages}/120 brackets complete · ${fmt(c.loggedCrafts)} crafts recorded</p>
      ${d.primary?'<div class="notice estimate">This is the character attached to the original tracker. Record or undo its crafts there; existing history is included here. <button type="button" class="button secondary small" data-view="crafting">Open crafting tracker</button></div>':''}
      <div class="wac-filters"><label>Profession <select data-wac="profession">${profs.map(p=>`<option ${p===profession?'selected':''}>${h(p)}</option>`).join('')}</select></label><label>Bracket <select data-wac="stage">${stages.map(s=>`<option value="${h(s.id)}" ${s.id===stageId?'selected':''}>${s.start}–${s.end}${s.closed?' · Done':''}</option>`).join('')}</select></label></div>
      ${stage?`<div class="wac-breakdown wac-stage"><div><h3>Remaining bracket inputs</h3>${stageInputs}<p class="wac-muted">${fmt(stage.logged)} / ${fmt(stage.crafts)} crafts logged${stage.apiClosed?' · Completed by API':stage.manualClosed?' · Manually closed':''}</p></div>
      ${d.primary?'':`<div><h3>Record crafts</h3><label>Crafts <input type="number" min="1" max="1000000" data-wac="craftCount" value="${draft.count}"></label>
      <label>Ingredient <select data-wac="ingredient"><option value="">No ingredient</option>${ingredients.map(k=>`<option value="${h(k)}" ${k===draft.ingredient?'selected':''}>${h(rows.find(x=>x.key===k)?.name||k)}</option>`).join('')}</select></label>
      <label>Slots <select data-wac="slots">${Array.from({length:7},(_,i)=>`<option value="${i}" ${i===draft.slots?'selected':''}>${i}</option>`).join('')}</select></label>
      <div class="button-row"><button type="button" class="button primary" data-wac="log" ${stage.closed?'disabled':''}>Record crafts</button><button type="button" class="button secondary" data-wac="close" ${stage.apiClosed?'disabled':''}>${stage.manualClosed?'Reopen bracket':'Reached level '+stage.end}</button></div></div>`}</div>`:''}
      ${d.ledger.length?'<h3>Account craft history (latest 100)</h3>'+d.ledger.map(x=>`<div class="wac-line"><span>${fmt(x.count)} crafts · ${h(x.stage)} · ${h(new Date(x.time).toLocaleString())}</span><button type="button" class="button secondary small" data-wac-undo="${h(x.id)}">Undo</button></div>`).join(''):''}`;
  }
  page.addEventListener('click',e=>{
    const button=e.target.closest('button');if(!button||button.disabled)return;
    const a=button.dataset.wac;
    if(a==='jump-progress'){document.getElementById('wac-progress')?.scrollIntoView({behavior:'smooth',block:'start'});}
    if(a==='all'){selectedDraft=new Set(report.characters.filter(c=>c.eligible).slice(0,100).map(c=>c.id));dirty=true;drawCharacters();}
    if(a==='none'){selectedDraft.clear();dirty=true;drawCharacters();}
    if(a==='apply')act({action:'select',selected:[...selectedDraft]});
    if(a==='completed'){completedOpen=!completedOpen;drawItems();}
    if(button.dataset.wacExpand){const k=button.dataset.wacExpand;openRows.has(k)?openRows.delete(k):openRows.add(k);drawItems();}
    if(button.dataset.wacSaveStock){const k=button.dataset.wacSaveStock;const field=Array.from(page.querySelectorAll('[data-wac-stock]')).find(x=>x.dataset.wacStock===k);if(field&&field.value!==''&&field.checkValidity())act({action:'stock',key:k,value:Number(field.value)});}
    if(button.dataset.wacLiveStock)act({action:'use_live',key:button.dataset.wacLiveStock});
    if(button.dataset.wacBeacon){const item=report.rows.find(x=>x.key===button.dataset.wacBeacon);if(item)document.dispatchEvent(new CustomEvent('wynn-account-beacon',{detail:{key:item.key,name:item.name}}));}
    if(a==='log'){const field=q('craftCount');if(field?.value&&field.checkValidity())act({action:'log',character:detail,stage:stageId,count:Number(field.value),ingredient:draft.ingredient,slots:draft.slots});}
    if(a==='close'){const s=report.detail.stages.find(x=>x.id===stageId);if(s&&!s.apiClosed&&(s.manualClosed||confirm('Reached level '+s.end+' on this character?')))act({action:'close',character:detail,stage:stageId,closed:!s.manualClosed});}
    if(button.dataset.wacUndo&&confirm('Undo this character’s craft record?'))act({action:'undo',character:detail,id:button.dataset.wacUndo});
  });
  page.addEventListener('change',e=>{
    const x=e.target,a=x.dataset.wac;
    if(x.dataset.wacCharacter){x.checked?selectedDraft.add(x.dataset.wacCharacter):selectedDraft.delete(x.dataset.wacCharacter);dirty=true;q('apply').disabled=false;x.closest('.wac-char')?.classList.toggle('chosen',x.checked);}
    if(a==='type'||a==='filter')drawItems();
    if(a==='detailSelect'){detail=x.value;profession='';stageId='';draft.stage='';drawDetail();load(true);}
    if(a==='profession'){profession=x.value;stageId='';draft.stage='';drawDetail();}
    if(a==='stage'){stageId=x.value;draft.stage='';drawDetail();}
    if(a==='slots'){draft.slots=Number(x.value);if(draft.slots===0)draft.ingredient='';else if(!draft.ingredient)draft.ingredient=Array.from(q('ingredient').options).find(o=>o.value)?.value||'';drawDetail();}
    if(a==='ingredient'){draft.ingredient=x.value;draft.slots=x.value?(draft.slots||6):0;drawDetail();}
  });
  page.addEventListener('input',e=>{if(e.target===q('search'))drawItems();if(e.target===q('craftCount'))draft.count=Number(e.target.value)||1;});
  const originalSetView=setView;
  setView=function(v){
    if(v!=='account'){document.body.classList.remove('wac-open');return originalSetView(v);}
    view='account';document.body.classList.add('wac-open');
    document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!=='account');
    document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view==='account'));
    const bread=document.getElementById('breadcrumb');if(bread)bread.textContent='Account plan';
    window.scrollTo({top:0});load(true);
  };
  setInterval(()=>load(),3000);
})();
