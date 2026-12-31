/* Stage-aware ingredient comparison and explicit, server-validated substitutions. */
(()=>{
  'use strict';
  const normal=s=>String(s??'').normalize('NFKC').toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_+|_+$/g,'');
  const professionKey=s=>({armoring:'armouring',jewelling:'jeweling',jewelry:'jeweling'}[normal(s)]||normal(s));
  const whole=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
  function eligible(row,stage,floor){
    return whole(row.level,0,200)&&row.level<=floor&&Array.isArray(row.professions)&&row.professions.some(p=>professionKey(p)===professionKey(stage.profession));
  }
  function matches(row,item){
    const ids=[normal(row.name),normal(row.internalName)].filter(Boolean);
    return ids.includes(normal(item.name))||ids.includes(normal(item.id));
  }
  function matchUnique(rows,item){
    const found=rows.filter(x=>matches(x,item));return found.length===1?found[0]:null;
  }
  function stockFor(row,stage,tracker){
    const found=(tracker?.rows||[]).filter(x=>x.type==='INGREDIENT'&&matches(row,x));
    if(found.length!==1)return null;
    const item=found[0];
    // Absent inventory observation != zero. Reserve other known guide requirements.
    if(!(item.manual||item.live)||!whole(item.have,0,2e9)||!whole(item.remaining,0,2e9))return null;
    const reserved=Math.max(0,item.remaining-(stage.remaining?.[item.key]||0));
    return {have:item.have,reserved,available:Math.max(0,item.have-reserved),source:item.manual?'Manual count':tracker.connection?.status==='live'?'Game / cached banks':'Last known game count'};
  }
  function evaluate(m,target=null){
    if(!m||!whole(m.crafts,1,100000)||!Number.isFinite(m.xp)||m.xp<=0||m.xp>1e12||
       !whole(m.gathered,1,2e9)||!Number.isFinite(m.farmMinutes)||m.farmMinutes<=0||m.farmMinutes>1e6||
       !Number.isFinite(m.craftSeconds)||m.craftSeconds<=0||m.craftSeconds>86400||
       !Number.isFinite(m.materialSeconds)||m.materialSeconds<0||m.materialSeconds>86400)return null;
    const xpPerCraft=m.xp/m.crafts,perMinute=m.gathered/m.farmMinutes;
    const seconds=m.craftSeconds+m.materialSeconds+6*60/perMinute;
    const xpPerHour=xpPerCraft*3600/seconds;
    if(!Number.isFinite(xpPerHour)||xpPerHour<=0)return null;
    const crafts=Number.isFinite(target)&&target>0?Math.ceil(target/xpPerCraft):null;
    if(crafts!==null&&!Number.isSafeInteger(crafts*6))return null;
    return {xpPerCraft,perMinute,secondsPerCraft:seconds,xpPerHour,crafts,ingredients:crafts===null?null:crafts*6,hours:crafts===null?null:crafts*seconds/3600};
  }
  function compare(rows,stage,floor,tracker,batch,sort,readMeasurement,target){
    if(!whole(floor,stage.start,stage.end-1))return [];
    const result=rows.filter(x=>eligible(x,stage,floor)).map(r=>{
      const stock=stockFor(r,stage,tracker),test=evaluate(readMeasurement(r.key),target);
      return {...r,stock,test,guide:(stage.guideIngredients||stage.ingredients).some(i=>matches(r,i)),coverage:stock===null?null:Math.min(batch,Math.floor(stock.available/6))};
    });
    const xp=(a,b)=>(b.tier??-1)-(a.tier??-1)||b.level-a.level||a.name.localeCompare(b.name);
    const remainingFarm=r=>{
      if(!r.test)return Infinity;
      const crafts=r.test.crafts??batch,needed=Math.max(0,crafts*6-(r.stock?.available??0));
      return needed/r.test.perMinute;
    };
    const covered=r=>r.stock&&r.stock.available>=6*(r.test?.crafts??batch)?1:0;
    const easy=(a,b)=>covered(b)-covered(a)||
      Number(!!b.test)-Number(!!a.test)||
      (remainingFarm(a)-remainingFarm(b)||0)||
      (b.coverage??-1)-(a.coverage??-1)||b.sourceCount-a.sourceCount||xp(a,b);
    result.sort((a,b)=>sort==='easy'?easy(a,b):sort==='materials'?(b.test?.xpPerCraft??-1)-(a.test?.xpPerCraft??-1)||xp(a,b):
      sort==='guide'?Number(b.guide)-Number(a.guide)||easy(a,b):sort==='measured'?(b.test?.xpPerHour??-1)-(a.test?.xpPerHour??-1)||xp(a,b):
      sort==='stock'?(b.coverage??-1)-(a.coverage??-1)||xp(a,b):
      sort==='sources'?b.sourceCount-a.sourceCount||xp(a,b):xp(a,b));
    return result;
  }
  if(typeof module!=='undefined'&&module.exports){module.exports={eligible,matchUnique,stockFor,evaluate,compare};return;}
  if(typeof document==='undefined')return;
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav');
    if(!main||!nav||document.getElementById('ingredient-optimizer'))return;
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const number=(v,d=0)=>Number.isFinite(v)?v.toLocaleString(undefined,{maximumFractionDigits:d}):'—';
    const getState=()=>typeof state!=='undefined'?state:null;
    const navButton=document.createElement('button');navButton.className='nav';navButton.dataset.view='ingredient-optimizer';navButton.title='Ingredient optimizer';navButton.innerHTML='<span class="nav-icon">⚒</span> Ingredient optimizer';nav.append(navButton);
    const page=document.createElement('section');page.id='ingredient-optimizer';page.className='view wif wio';page.hidden=true;
    page.innerHTML=`
      <div class="page-heading"><div><h1>Ingredient optimizer</h1><p>Compare eligible ingredients, preview the changes, and update only the remaining crafting plan.</p></div></div>
      <div class="notice estimate" data-wio="status" role="status">Loading the shared ingredient catalog…</div>
      <section class="list-panel">
        <div class="wif-toolbar"><label>Profession<select data-wio="profession"></select></label><label>Guide bracket<select data-wio="stage"></select></label><label>Recipe lower level<input class="textfield" type="number" min="1" max="200" data-wio="floor"></label><label>Batch crafts<input class="textfield" type="number" min="1" max="1000000" data-wio="batch" value="10"></label><label>Target XP (optional)<input class="textfield" type="number" min="1" max="1000000000000" data-wio="target" placeholder="Remaining XP"></label></div>
        <div class="wio-info">Use the lower level of the recipe range actually selected in-game. Only candidates usable by this profession at or below that level are listed. Tier 1 materials, no XP or speed bombs. Saved XP measurements use six identical ingredients.</div>
        <div class="section-heading"><div><h2>Guide ingredients</h2><p>Eligibility and remaining guide quantities for this bracket.</p></div></div><div data-wio="guide"></div><div class="wio-plan-current" data-wio="currentPlan"></div>
      </section>
      <section class="list-panel"><div class="section-heading"><div><h2>Alternatives</h2><p>Higher ingredient level and quality can improve crafting XP. Actual gains and farming yield require measurement.</p></div></div>
        <div class="wif-toolbar"><label class="wif-search">Search eligible ingredients<input class="textfield" type="search" data-wio="search" placeholder="Search names…" autocomplete="off"></label><label>Rank by<select data-wio="sort"><option value="easy">Easy farming</option><option value="measured">Fastest leveling (measured XP/h)</option><option value="stock">Use existing stock first</option><option value="materials">Minimum materials (measured XP/craft)</option><option value="guide">Original guide first</option><option value="potential">Higher tier, then level</option><option value="sources">Most recorded drop locations</option></select></label><label>Tier<select data-wio="tier"><option value="all">All tiers</option><option value="0">0 stars</option><option value="1">1 star</option><option value="2">2 stars</option><option value="3">3 stars</option><option value="unknown">Unknown</option></select></label></div>
        <div class="wio-preferences"><label><input type="checkbox" data-wio="showExcluded"> Show blacklisted ingredients</label><button class="button secondary small" data-wio="clearExcluded">Clear blacklist</button></div><div class="wio-info" data-wio="stockNote">Stock counts come from the current tracked cart only; untracked items are unknown.</div><div data-wio="results"></div><div class="wif-pagination"><button class="button secondary small" data-wio="prev">Previous</button><span data-wio="pagination"></span><button class="button secondary small" data-wio="next">Next</button></div>
      </section>
      <section class="list-panel" data-wio="substitution" hidden>
        <div class="section-heading"><div><h2 data-wio="planName">Change ingredient</h2><p>Preview adjusted outstanding crafts, materials, and ingredients before committing.</p></div></div>
        <div class="form-body">
          <div class="wio-measure-grid">
            <label>Estimate method<select data-wio="planMode"><option value="manual">Enter remaining crafts</option><option value="measured">Measured XP and target XP</option></select></label>
            <label>Remaining crafts<input class="textfield" data-wio="planCrafts" type="number" min="1" max="1000000"></label>
            <label>Ingredients per craft<select data-wio="planSlots">${Array.from({length:6},(_,i)=>'<option value="'+(i+1)+'" '+(i===5?'selected':'')+'>'+ (i+1)+'</option>').join('')}</select></label>
          </div>
          <label class="wio-check"><input type="checkbox" data-wio="sameCosts"> I verified this recipe uses the same Tier 1 material quantities as the guide.</label>
          <p class="wio-info" data-wio="planHelp"></p>
          <div class="button-row"><button class="button secondary" data-wio="planPreview">Preview shopping list</button><button class="button primary" data-wio="planApply" disabled>Apply substitution</button><button class="button secondary" data-wio="planCancel">Cancel</button></div>
          <div data-wio="planResult" aria-live="polite"></div>
        </div>
      </section>
      <section class="list-panel" data-wio="measurement" hidden><div class="section-heading"><div><h2 data-wio="measureName">Measure ingredient</h2><p>Record a test batch for this exact recipe level. Measure only like-for-like, unboosted crafts with six copies of this ingredient.</p></div></div>
      <div class="form-body"><div class="wio-measure-grid"><label>Test crafts<input class="textfield" data-wio="sampleCrafts" type="number" step="1" min="1" placeholder="10"></label><label>Total crafting XP earned<input class="textfield" data-wio="sampleXP" type="number" min="1"></label><label>Ingredients collected<input class="textfield" data-wio="farmQty" type="number" min="1"></label><label>Farming time (minutes)<input class="textfield" data-wio="farmMinutes" type="number" min="0.01" step="any"></label><label>Crafting seconds per craft<input class="textfield" data-wio="craftSeconds" type="number" min="0.1" step="any"></label><label>Material acquisition seconds per craft<input class="textfield" data-wio="materialSeconds" type="number" min="0" step="any" placeholder="0 if already stocked"></label></div>
      <div class="button-row"><button class="button primary" data-wio="save">Save measurement</button><button class="button secondary" data-wio="remove">Clear measurement</button></div><p class="wio-info" data-wio="measureResult" role="status"></p></div></section>`;
    main.append(page);
    const q=k=>page.querySelector('[data-wio="'+k+'"]');
    const storageKey='wynncompanion.ingredientMeasurements.v1';let saved={};
    try{const x=JSON.parse(localStorage.getItem(storageKey)||'{}');if(x&&typeof x==='object'&&!Array.isArray(x))saved=x;}catch{}
    let packet=null,loading=false,pageNum=1,lastPoll=0,selected='',stageId='',lastStock='',selectorSignature='',measurementOwner='';
    let planKey='',planContext='',planPreview=null,planBusy=false,rankOwner='',preferences={};
    const prefsKey='wynncompanion.ingredientPreferences.v1';try{const v=JSON.parse(localStorage.getItem(prefsKey)||'{}');if(v&&typeof v==='object'&&!Array.isArray(v))preferences=v;}catch{}
    const stage=()=>getState()?.stages?.find(x=>x.id===stageId);
    const floor=()=>q('floor').value===''?null:Number(q('floor').value);
    const batch=()=>whole(Number(q('batch').value),1,1e6)?Number(q('batch').value):10;
    const target=()=>q('target').value!==''&&Number(q('target').value)>0?Number(q('target').value):null;
    const owner=()=>JSON.stringify([getState()?.professionSync?.playerUuid||getState()?.professionSync?.player||getState()?.instance||'local',getState()?.professionSync?.selectedCharacter||'unassigned']);
    const pref=()=>preferences[owner()]??=( {sort:'easy',excluded:[]} );
    function savePrefs(){try{localStorage.setItem(prefsKey,JSON.stringify(preferences));}catch{}}
    function excluded(key){return Array.isArray(pref().excluded)&&pref().excluded.includes(key);}
    const context=key=>JSON.stringify([owner(),stageId,floor(),key]);
    const read=key=>saved[context(key)];
    function persist(){try{localStorage.setItem(storageKey,JSON.stringify(saved));return true;}catch{return false;}}
    function ensureSelectors(preferred){
      const stages=getState()?.stages||[];if(!stages.length)return;
      const p=[...new Set(stages.map(x=>x.profession))];
      const chosen=stages.find(x=>x.id===preferred)||stages.find(x=>x.id===stageId)||stages.find(x=>!x.closed)||stages[0];
      const signature=chosen.profession+'|'+stages.map(s=>s.id+':'+s.closed).join(',');
      if(signature!==selectorSignature){selectorSignature=signature;
        q('profession').innerHTML=p.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');
        q('stage').innerHTML=stages.filter(x=>x.profession===chosen.profession).map(x=>'<option value="'+esc(x.id)+'">'+x.start+'–'+x.end+' · '+esc(x.recipe)+(x.closed?' (closed)':'')+'</option>').join('');
      }
      q('profession').value=chosen.profession;q('stage').value=chosen.id;
      if(stageId!==chosen.id){
        stageId=chosen.id;q('floor').min=chosen.start;q('floor').max=chosen.end-1;q('floor').value=chosen.substitution?.floor??chosen.start;
        q('batch').value=Math.max(1,chosen.closed?10:Math.max(0,chosen.crafts-chosen.logged)||10);pageNum=1;selected='';q('measurement').hidden=true;closePlan();
      }
    }
    function showGuide(s,catalog,lvl){
      const items=s.guideIngredients||s.ingredients||[];
      q('guide').innerHTML=items.length?items.map(i=>{
        const row=matchUnique(catalog,i),status=!packet?.loaded?'Catalog pending':!row?'Not uniquely matched in catalog':!whole(row.level,0,200)||!row.professions.length?'Eligibility unknown':eligible(row,s,lvl)?'Eligible at chosen level':'Not eligible at chosen level';
        return '<div class="wio-guide-row"><div><strong>'+esc(i.name)+'</strong><small>'+esc(status)+(row?' · Lv. '+number(row.level)+' · '+(row.tier==null?'Unknown tier':'Tier '+row.tier):'')+'</small></div><strong>'+(s.substitution?number(i.total)+' original':number(s.remaining?.[i.key]??0)+' left')+'</strong></div>';
      }).join(''):'<div class="empty-state">No ingredients in the selected guide bracket.</div>';
    }
    function draw(){
      ensureSelectors();if(rankOwner!==owner()){rankOwner=owner();q('sort').value=pref().sort||'easy';}if(planKey&&planContext!==context(planKey))closePlan();if(selected&&measurementOwner!==owner()){selected='';q('measurement').hidden=true;}const s=stage(),catalog=packet?.data||[],lvl=floor();
      if(!s){q('results').innerHTML='<div class="empty-state">Waiting for the crafting tracker.</div>';return;}
      if(!whole(lvl,s.start,s.end-1)){
        q('guide').innerHTML='<div class="empty-state">Enter a recipe level within '+s.start+'–'+(s.end-1)+'.</div>';q('results').innerHTML='';q('measurement').hidden=true;return;
      }
      showGuide(s,catalog,lvl);drawCurrentPlan(s);
      const tracker=getState(),term=q('search').value.toLowerCase().trim(),tier=q('tier').value||'all',sort=q('sort').value||'easy',count=batch();
      const candidates=compare(catalog,s,lvl,tracker,count,sort,read,target()).filter(r=>(!term||(r.name+' '+r.internalName).toLowerCase().includes(term))&&(tier==='all'||tier==='unknown'&&r.tier==null||String(r.tier)===tier)&&(!excluded(r.key)||q('showExcluded').checked));
      const mismatch=tracker?.professionSync?.activeCharacter&&tracker?.professionSync?.selectedCharacter&&tracker.professionSync.activeCharacter!==tracker.professionSync.selectedCharacter;
      q('stockNote').textContent='Available stock excludes amounts reserved by other brackets in the current cart. Unknown counts are not zero. '+(mismatch?'Active and selected characters differ; verify game stock before using it. ':'')+(tracker?.connection?.bankCachePossiblyIncomplete?'Bank cache may be incomplete. ':'')+(sort==='sources'?'Recorded locations are not drop rates or mobs per minute.':sort==='potential'?'Tier then level is a heuristic, not an XP formula.':sort==='measured'||sort==='materials'?'Measured rates are ranked first; untested ingredients remain below.':sort==='easy'?'Easy farming ranks known covered batches first, then measured farm time, stock and recorded locations. Unknown rates are never invented.':'Game counts can include cached banks; only use stock you have verified.');
      const size=40,pages=Math.max(1,Math.ceil(candidates.length/size));pageNum=Math.max(1,Math.min(pages,pageNum));
      q('pagination').textContent=candidates.length+' eligible · Page '+pageNum+' / '+pages;q('prev').disabled=pageNum<=1;q('next').disabled=pageNum>=pages;
      q('results').innerHTML=!packet?.loaded?'<div class="empty-state">Waiting for the official item catalog.</div>':!candidates.length?'<div class="empty-state">No eligible ingredients match these filters.</div>':
        '<div class="wio-row wio-head"><span>Ingredient</span><span>Tier / level</span><span>Usable stock</span><span>Recorded drops</span><span>Measured XP/h</span><span>Actions</span></div>'+candidates.slice((pageNum-1)*size,pageNum*size).map(r=>`<article class="wio-row"><div><strong>${esc(r.name)}</strong>${r.guide?'<small>In original guide</small>':''}</div><div><span class="wif-tier">${r.tier==null?'Unknown':r.tier===0?'0 stars':'★'.repeat(r.tier)}</span><small>Lv. ${number(r.level)}</small></div><div><strong>${r.stock?number(r.stock.available):'Unknown'}</strong><small>${r.stock?number(r.coverage)+' / '+number(count)+' crafts covered':'Not tracked'}</small></div><div><strong>${number(r.sourceCount)}</strong><small>Recorded points${r.test?' · '+number(r.test.perMinute,1)+'/min measured':''}</small></div><div><strong>${r.test?number(r.test.xpPerHour):'—'}</strong><small>${r.test?number(r.test.xpPerCraft,1)+' XP/craft':'Not measured'}${r.test?.crafts!=null?' · '+number(r.test.crafts)+' crafts for target':''}</small></div><div class="button-row"><button class="button secondary small" data-wio-measure="${esc(r.key)}">Measure</button><button class="button primary small" data-wio-locate="${esc(r.key)}">Find locations</button><button class="button primary small" data-wio-change="${esc(r.key)}" ${s.closed||s.substitution?.locked||!tracker?.ingredientPlan?.supported||excluded(r.key)?'disabled':''}>Change ingredient</button><button class="button secondary small" data-wio-exclude="${esc(r.key)}">${excluded(r.key)?'Unblacklist':'Blacklist'}</button></div></article>`).join('');
      if(selected)refreshMeasurementResult();
    }
    function drawCurrentPlan(s){
      const p=s.substitution,meta=getState()?.ingredientPlan;
      q('currentPlan').innerHTML=(p?'<div class="wio-active"><div><strong>Active substitution: '+esc(p.name)+'</strong><small>'+number(s.remainingCrafts)+' crafts remaining · '+p.slots+' slots · recipe Lv. '+p.floor+(p.locked?' · Locked':'')+' · '+esc(p.estimateMode==='measured'?'Measured XP estimate':'Manual estimate')+'</small><small>'+esc(p.trackingNote||'')+'</small></div><div class="button-row"><button class="button secondary small" data-wio-plan-action="track">Refresh live tracking</button><button class="button secondary small" data-wio-plan-action="lock">'+(p.locked?'Unlock':'Lock')+'</button><button class="button secondary small" data-wio-plan-action="restore" '+(p.locked?'disabled':'')+'>Restore guide</button></div></div>':'<div class="wio-info">Original guide is active for this bracket.</div>')+
        (meta?.undoStages?.includes(s.id)?'<button class="button secondary small wio-undo" data-wio-plan-action="undo" '+(p?.locked?'disabled':'')+'>Undo last plan change</button>':'')+
        (!meta?.supported?'<p class="wio-info">To apply substitutions, use the original bundled cart in Independent plan mode. Comparisons are still available.</p>':'');
    }
    function invalidatePreview(){
      planPreview=null;q('planApply').disabled=true;q('planResult').innerHTML='';
    }
    function closePlan(){planKey='';planContext='';q('substitution').hidden=true;invalidatePreview();}
    function openPlan(key){
      const s=stage(),r=packet?.data?.find(x=>x.key===key);
      if(!s||!r||s.closed||s.substitution?.locked||!eligible(r,s,floor())||!getState()?.ingredientPlan?.supported)return;
      planKey=key;planContext=context(key);q('substitution').hidden=false;
      q('planName').textContent='Change ingredient to '+r.name;
      q('planCrafts').value=Math.max(1,s.remainingCrafts??(s.crafts-s.logged));
      q('planSlots').value='6';q('sameCosts').checked=false;
      q('planMode').value=evaluate(read(key),target())?.crafts?'measured':'manual';
      planControls();invalidatePreview();q('substitution').scrollIntoView?.({behavior:'smooth',block:'start'});
    }
    function planControls(){
      const measured=q('planMode').value==='measured';q('planCrafts').disabled=measured;q('planSlots').disabled=measured;if(measured)q('planSlots').value='6';
      const x=evaluate(read(planKey),target());
      if(measured&&x?.crafts)q('planCrafts').value=x.crafts;
      q('planHelp').textContent=measured?(x?.crafts?'Measured sample: '+number(x.xpPerCraft,1)+' XP/craft · '+number(target())+' target XP.':'Enter remaining target XP above and save a six-ingredient sample for this ingredient first.'):'Enter your estimated remaining crafts, not the original entire bracket total. The guide amount is a starting estimate, not a verified XP formula.';
    }
    function planBody(){
      const s=stage();if(!planKey||!s||planContext!==context(planKey))throw Error('Choose an ingredient again.');
      const measured=q('planMode').value==='measured';
      if(measured&&!evaluate(read(planKey),target())?.crafts)throw Error('A measured sample and remaining target XP are required.');
      if(!measured&&(!whole(Number(q('planCrafts').value),1,1000000)))throw Error('Enter a positive whole number of remaining crafts.');
      return {stage:s.id,ingredient:planKey,floor:floor(),slots:Number(q('planSlots').value),estimateMode:measured?'measured':'manual',crafts:Number(q('planCrafts').value),measurement:measured?read(planKey):null,targetXP:target(),sameMaterialCosts:!!q('sameCosts').checked,owner:getState().ingredientPlan.owner};
    }
    async function planRequest(body){
      const response=await fetch('/api/ingredient-plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const data=await response.json();if(!response.ok)throw Error(data.error||'Ingredient plan request failed.');return data;
    }
    function showPreview(p){
      const sum=(key,kind)=>p.changes.filter(x=>!kind||x.type===kind).reduce((n,x)=>n+x[key],0);
      const metric=(label,b,a)=>'<tr><th>'+label+'</th><td>'+number(b)+'</td><td>'+number(a)+'</td></tr>';
      q('planResult').innerHTML='<div class="wio-preview"><h3>Shopping list preview</h3><table><thead><tr><th>Bracket requirement</th><th>Before</th><th>After</th></tr></thead><tbody>'+
        metric('Remaining crafts',p.craftsBefore,p.craftsAfter)+metric('Ingredients',sum('before','INGREDIENT'),sum('after','INGREDIENT'))+metric('Tier 1 materials',sum('before','MATERIAL'),sum('after','MATERIAL'))+
        metric('To acquire (affected shopping rows)',sum('neededBefore'),sum('neededAfter'))+
        '</tbody></table><table><thead><tr><th>Item</th><th>Bracket before → after</th><th>To acquire before → after</th><th>Known stock</th></tr></thead><tbody>'+p.changes.map(x=>'<tr><th>'+esc(x.name)+'</th><td>'+number(x.before)+' → '+number(x.after)+'</td><td>'+number(x.neededBefore)+' → '+number(x.neededAfter)+'</td><td>'+number(x.onHand)+'</td></tr>').join('')+
        '</tbody></table><p class="wio-info">'+esc(p.warning)+' Unknown stock is conservatively counted as unacquired in this preview. Applying also registers new items in the standard independent bridge list when available.</p></div>';
      q('planApply').disabled=false;
    }
    async function previewPlan(){
      if(planBusy)return;planBusy=true;invalidatePreview();
      try{const body=planBody(),ctx=planContext,p=await planRequest({...body,action:'preview'});if(ctx!==planContext)return;planPreview={body,data:p};showPreview(p);}
      catch(e){q('planResult').textContent=e.message;}finally{planBusy=false;}
    }
    async function applyPlan(){
      if(planBusy||!planPreview)return;
      const p=planPreview,ctx=planContext;planBusy=true;q('planApply').disabled=true;
      try{const next=await planRequest({...p.body,action:'apply',token:p.data.token});if(ctx!==planContext)return;state=next;closePlan();draw();toast('Substitution applied. Shopping list and crafting tracker updated.');}
      catch(e){invalidatePreview();q('planResult').textContent=e.message;}finally{planBusy=false;}
    }
    async function managePlan(kind){
      if(planBusy||!stage())return;const sid=stageId,ownerId=getState()?.ingredientPlan?.owner;
      if((kind==='restore'||kind==='undo')&&!confirm(kind==='restore'?'Restore the original guide for this bracket? Logged crafts are retained.':'Undo the last change to this bracket? Logged crafts are retained.'))return;
      planBusy=true;
      try{const next=await planRequest({action:kind,stage:sid,owner:ownerId,locked:!stage().substitution?.locked});state=next;closePlan();draw();toast(kind==='track'?'Live tracking registration checked.':'Crafting plan updated.');}
      catch(e){toast(e.message,true);}finally{planBusy=false;}
    }
    const fields={crafts:'sampleCrafts',xp:'sampleXP',gathered:'farmQty',farmMinutes:'farmMinutes',craftSeconds:'craftSeconds',materialSeconds:'materialSeconds'};
    function refreshMeasurementResult(){
      const m=read(selected),test=evaluate(m,target()),s=stage();if(!test||!s){q('measureResult').textContent='No valid saved measurement yet.';return;}
      let text=number(test.xpPerCraft,1)+' XP/craft · '+number(test.perMinute,1)+' ingredients/min · '+number(test.xpPerHour)+' XP/hour (farming + crafting + entered material time)';
      if(test.crafts!==null){text+=' · Target estimate: '+number(test.crafts)+' crafts, '+number(test.ingredients)+' ingredients, '+number(test.hours,2)+' hours, '+s.materials.map(x=>number(x.perCraft*test.crafts)+' '+x.name).join(' + ');}
      q('measureResult').textContent=text+'. Estimates, not guarantees.';
    }
    function openMeasurement(key){
      const s=stage(),row=packet?.data?.find(r=>r.key===key);if(!row||!s||!eligible(row,s,floor()))return;
      selected=key;measurementOwner=owner();q('measurement').hidden=false;q('measureName').textContent='Measure '+row.name;
      const m=read(key);for(const [k,id] of Object.entries(fields))q(id).value=m?.[k]??'';
      refreshMeasurementResult();q('measurement').scrollIntoView?.({behavior:'smooth',block:'start'});
    }
    async function load(){
      if(page.hidden||loading)return;loading=true;lastPoll=Date.now();
      try{const response=await fetch('/api/ingredients',{cache:'no-store'});if(!response.ok)throw Error('Local ingredient catalog unavailable.');
        packet=await response.json();q('status').textContent=packet.error?(packet.loaded?'Using last known ingredient catalog · ':'')+packet.error:packet.loaded?'Official ingredient catalog · cached; no extra per-item API requests.':'Loading ingredient catalog…';draw();
      }catch(e){q('status').textContent=e.message+' Existing results may be stale.';}finally{loading=false;}
    }
    q('profession').addEventListener('change',()=>{const ss=getState()?.stages||[];const wanted=ss.find(x=>x.profession===q('profession').value&&!x.closed)||ss.find(x=>x.profession===q('profession').value);if(wanted)ensureSelectors(wanted.id);draw();});
    q('stage').addEventListener('change',()=>{ensureSelectors(q('stage').value);draw();});
    for(const k of ['floor','batch','target','search','tier','sort'])q(k).addEventListener(['tier','sort'].includes(k)?'change':'input',()=>{if(k==='floor'){selected='';q('measurement').hidden=true;closePlan();}if(k==='sort'){pref().sort=q('sort').value;savePrefs();}if(k==='target'&&planKey){invalidatePreview();planControls();}pageNum=1;draw();});
    for(const k of ['planMode','planCrafts','planSlots','sameCosts'])q(k).addEventListener(k==='planCrafts'?'input':'change',()=>{planControls();invalidatePreview();});
    q('planPreview').addEventListener('click',previewPlan);q('planApply').addEventListener('click',applyPlan);q('planCancel').addEventListener('click',closePlan);
    q('showExcluded').addEventListener('change',()=>{pageNum=1;draw();});q('clearExcluded').addEventListener('click',()=>{pref().excluded=[];savePrefs();draw();});
    q('prev').addEventListener('click',()=>{pageNum--;draw();});q('next').addEventListener('click',()=>{pageNum++;draw();});
    q('save').addEventListener('click',()=>{
      if(!selected||!stage()||measurementOwner!==owner())return;const m={};
      for(const [k,id] of Object.entries(fields)){if(q(id).value.trim()===''){q('measureResult').textContent='Complete every field, including material acquisition time (0 if already stocked).';return;}m[k]=Number(q(id).value);}
      if(!evaluate(m,target())){q('measureResult').textContent='Enter positive sample/farm/craft amounts and a nonnegative material acquisition time.';return;}
      saved[context(selected)]=m;const ok=persist();if(planKey===selected){invalidatePreview();planControls();}draw();if(!ok)toast('Measurement valid for this session, but browser storage could not be saved.',true);else toast('Measurement saved for this recipe and character.');
    });
    q('remove').addEventListener('click',()=>{if(!selected||measurementOwner!==owner())return;delete saved[context(selected)];persist();if(planKey===selected){invalidatePreview();planControls();}for(const id of Object.values(fields))q(id).value='';draw();});
    page.addEventListener('click',e=>{
      const b=e.target.closest('[data-wio-measure],[data-wio-locate],[data-wio-change],[data-wio-plan-action],[data-wio-exclude]');if(!b||b.disabled)return;
      if(b.dataset.wioChange){openPlan(b.dataset.wioChange);return;}
      if(b.dataset.wioPlanAction){managePlan(b.dataset.wioPlanAction);return;}
      if(b.dataset.wioExclude){const k=b.dataset.wioExclude;pref().excluded=excluded(k)?pref().excluded.filter(x=>x!==k):[...pref().excluded,k];savePrefs();if(k===planKey)closePlan();draw();return;}
      if(b.dataset.wioMeasure)openMeasurement(b.dataset.wioMeasure);
      else{const row=packet?.data?.find(x=>x.key===b.dataset.wioLocate);if(row&&typeof window.wynnOpenGatheringLocation==='function')window.wynnOpenGatheringLocation({key:row.key,name:row.name});}
    });
    // Open at the selected bracket from the existing crafting tracker.
    function decorate(){
      const form=document.getElementById('craftForm');if(!form||typeof selectedStage==='undefined'||!selectedStage||form.querySelector('[data-wio-stage]'))return;
      const row=document.createElement('div');row.className='wio-craft-link';const b=document.createElement('button');b.type='button';b.className='button secondary';b.dataset.wioStage=selectedStage;b.textContent='Change ingredient / compare alternatives';row.append(b);form.append(row);
      b.addEventListener('click',()=>{ensureSelectors(b.dataset.wioStage);setView('ingredient-optimizer');});
    }
    if(typeof renderCrafting==='function'){const previous=renderCrafting;renderCrafting=function(...args){const result=previous.apply(this,args);decorate();return result;};decorate();}
    const previous=setView;
    setView=function(v){
      if(v!=='ingredient-optimizer')return previous(v);
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));document.getElementById('breadcrumb').textContent='Ingredient optimizer';window.scrollTo({top:0});ensureSelectors(!stageId&&typeof selectedStage!=='undefined'?selectedStage:undefined);draw();load();
    };
    setInterval(()=>{if(page.hidden)return;const s=getState(),sig=String(s?.revision)+'|'+owner()+'|'+(s?.professionSync?.activeCharacter||'')+'|'+(s?.connection?.status||'');
      if(sig!==lastStock){lastStock=sig;draw();}
      if(Date.now()-lastPoll>(packet?.busy?1500:15000))load();
    },1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
