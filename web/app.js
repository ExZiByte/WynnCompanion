'use strict';
const $=id=>document.getElementById(id), nf=new Intl.NumberFormat(), fmt=n=>nf.format(n);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=(a,b)=>b?Math.max(0,Math.min(100,Math.round(100*a/b))):100;
let state=null,view='shopping',filter='all',completedExpanded=true,profession='Scribing',selectedStage='',draft={stage:'',count:1,ingredient:'',slots:6},busy=false,toastTimer,sort='name';
let lastRevision=null;
const labels={live:'Live game connection',waiting:'Waiting for game',updating:'Refreshing counts',stale:'Last known counts',error:'Bridge error','file-only':'Cart file only',offline:'Not connected'};
function toast(message,error=false){clearTimeout(toastTimer);const el=$('toast');el.textContent=message;el.classList.toggle('error',error);el.hidden=false;toastTimer=setTimeout(()=>el.hidden=true,error?6500:3500)}
async function request(path,body){const response=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const obj=await response.json();if(!response.ok)throw new Error(obj.error||'Request failed');return obj}
async function action(data,message){busy=true;try{state=await request('/api/action',data);lastRevision=null;render(true);if(message)toast(message);return true}catch(e){toast(e.message,true);return false}finally{busy=false}}
async function poll(){if(busy)return;try{const next=await request('/api/state');state=next;render(false)}catch(e){$('sideStatus').innerHTML='<span class="status-dot warn"></span><span>Server unavailable</span>'}}
function setView(v){if(!['shopping','crafting','settings'].includes(v))return;view=v;document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));$('breadcrumb').textContent={shopping:'Shopping list',crafting:'Crafting tracker',settings:'Settings'}[v];render(true);window.scrollTo({top:0});}
function render(force){if(!state)return;const c=state.connection,s=state.summary;
  $('navOutstanding').textContent=fmt(s.entries-s.completed);$('navPending').hidden=!state.pending.length;$('navPending').textContent=state.pending.length;
  $('sideStatus').innerHTML='<span class="status-dot '+(c.status==='live'?'live':c.status==='offline'?'':'warn')+'"></span><span>'+esc(labels[c.status]||c.status)+'</span>';
  // Never replace focused form fields while the user is editing.
  const focused=document.activeElement;
  const editing=focused&&['INPUT','SELECT','TEXTAREA'].includes(focused.tagName)&&!['search','typeFilter','sortFilter'].includes(focused.id);
  if(view==='shopping'){renderSummary();if(force||(!editing&&lastRevision!==state.revision))renderShopping();}
  if(view==='crafting'&&(force||(!editing&&lastRevision!==state.revision)))renderCrafting();
  if(view==='settings'){renderConnection();if(force||(!editing&&lastRevision!==state.revision))renderSettings();}
  if(!editing||force)lastRevision=state.revision;
}
function renderSummary(){const s=state.summary,c=state.connection;
  $('cartName').textContent=state.cartName+(state.mode==='follow'?' • Following game cart':' • Independent plan'+(state.ingredientPlan?.active?' · '+state.ingredientPlan.active+' substituted brackets':''));
  $('summary').innerHTML=[
    ['Outstanding items',fmt(s.entries-s.completed),fmt(s.completed)+' of '+fmt(s.entries)+' completed',''],
    ['Still to acquire',fmt(s.needed),fmt(s.have)+' units currently available','warning'],
    ['Remaining requirements',fmt(s.remaining),fmt(s.base-s.remaining)+' units used or retired',''],
    ['Crafts recorded',fmt(s.loggedCrafts),'Across all eight professions','accent']
  ].map(a=>'<div class="stat"><div class="label">'+a[0]+'</div><strong class="'+a[3]+'">'+a[1]+'</strong><div class="sub">'+a[2]+'</div></div>').join('');
  const banner=$('liveBanner');
  banner.hidden=false;
  if(c.status==='live'){
    if(!c.bankCacheAvailable||c.bankCachePossiblyIncomplete)banner.textContent=c.bankCacheAvailable?'Live inventory + cached banks. Some bank pages may be missing or stale. Visit them in-game to refresh.':'Live inventory connected. No bank cache is available yet; banked items may be missing.';
    else {banner.hidden=true;banner.textContent='';}
  }else banner.textContent=(state.lastLiveAt?'Last known game counts are displayed. ':'Manual checklist mode. ')+(c.message||labels[c.status]||'')+' Set quantities directly or connect the Fabric bridge in Settings.';
}
function renderShopping(){
  const q=$('search').value.trim().toLowerCase(),type=$('typeFilter').value;sort=$('sortFilter').value;
  const rows=state.rows.filter(x=>(type==='all'||x.type===type)&&(x.name.toLowerCase().includes(q)||x.id.includes(q)));
  rows.sort((a,b)=>sort==='needed'?b.needed-a.needed||a.name.localeCompare(b.name):sort==='remaining'?b.remaining-a.remaining||a.name.localeCompare(b.name):sort==='progress'?pct(b.have,b.remaining)-pct(a.have,a.remaining)||a.name.localeCompare(b.name):a.name.localeCompare(b.name));
  const out=rows.filter(x=>!x.complete),done=rows.filter(x=>x.complete);
  $('allCount').textContent=fmt(rows.length);$('outCount').textContent=fmt(out.length);$('doneCount').textContent=fmt(done.length);
  const columns='<div class="column-labels"><span></span><span>Item</span><span>Required</span><span>On hand</span><span>To acquire</span><span class="progress-col">Progress</span></div>';
  let html=columns;
  if(filter!=='completed')html+='<div class="group-heading">Outstanding <span class="count">'+fmt(out.length)+' items</span></div>'+(out.length?out.map(itemRow).join(''):'<div class="empty-state">No outstanding items'+(q?' match this search.':'.')+'</div>');
  if(filter!=='outstanding')html+='<div class="completed-group"><button class="group-toggle" id="completedToggle" aria-expanded="'+(filter==='completed'||completedExpanded)+'">✓ Completed <span class="count">'+fmt(done.length)+' items</span><span class="chev">'+(filter==='completed'||completedExpanded?'▴':'▾')+'</span></button>'+((filter==='completed'||completedExpanded)?(done.length?done.map(itemRow).join(''):'<div class="empty-state">Completed items move here automatically.</div>'):'')+'</div>';
  $('shoppingList').innerHTML=html;
}
function itemRow(x){
  const k=esc(x.key),t=x.type==='MATERIAL'?'Material <span class="tier">· T'+x.tier+'</span>':'Ingredient';
  let sub=x.manual?'Manual override':x.live?((state.connection.status==='live'?'Game':'Cached')+' · '+fmt(x.live.inventory)+' inventory'):'Manual count';
  let tooltip=x.live?'Inventory '+fmt(x.live.inventory)+'; account bank '+fmt(x.live.accountBank)+'; character bank '+fmt(x.live.characterBank)+'; misc '+fmt(x.live.miscBucket):'No game count yet';
  const disabled=x.remaining===0||x.complete&&!x.manual;
  return '<div class="item-row '+(x.complete?'complete':'')+'" data-row="'+k+'"><button class="check '+(x.complete?'done':'')+'" data-check="'+k+'" aria-label="'+esc(x.complete?'Clear manual completion for '+x.name:'Mark '+x.name+' acquired')+'" title="'+esc(x.complete?'Completed by current quantity':'Set on-hand quantity to requirement')+'" '+(disabled?'disabled':'')+'>'+(x.complete?'✓':'')+'</button><div><div class="item-name">'+esc(x.name)+'</div><div class="item-tag">'+t+'</div></div><div class="required" title="Original requirement '+fmt(x.base)+'">'+fmt(x.remaining)+(x.removed?'<small>'+fmt(x.removed)+' deducted</small>':'')+'</div><div class="owned" title="'+esc(tooltip)+'"><input type="number" inputmode="numeric" min="0" max="2000000000" step="1" class="'+(x.manual?'manual':'')+'" data-count="'+k+'" aria-label="On hand '+esc(x.name)+'" value="'+x.have+'"><small>'+esc(sub)+'</small>'+(x.manual?'<button class="reset" data-live="'+k+'">Use game count</button>':'')+'</div><div class="remain">'+(x.remaining===0?'Done':fmt(x.needed))+(x.complete&&x.remaining>0?'<small>Acquired</small>':'')+'</div><div class="progress-col"><div class="progress-track" role="progressbar" aria-label="'+esc(x.name)+' acquired" aria-valuenow="'+pct(x.have,x.remaining)+'" aria-valuemin="0" aria-valuemax="100"><span style="width:'+pct(x.have,x.remaining)+'%"></span></div><div class="progress-label">'+pct(x.have,x.remaining)+'%</div></div></div>';
}
function activeStage(){const stages=state.stages.filter(s=>s.profession===profession);return stages.find(s=>s.id===selectedStage)||stages.find(s=>!s.closed&&s.logged<s.crafts)||stages[0]}
function syncDraft(s){const recipeKey=s.substitution?s.substitution.key+':'+s.substitution.slots:'guide';if(draft.stage!==s.id||draft.recipeKey!==recipeKey){draft={stage:s.id,recipeKey,count:1,slots:s.substitution?.slots??6,ingredient:(s.ingredients.find(i=>s.remaining[i.key]>0)||s.ingredients[0]||{}).key||''};if(!draft.ingredient)draft.slots=0;}selectedStage=s.id}
function renderCrafting(){
  const grouped={};state.stages.forEach(s=>(grouped[s.profession]??=[]).push(s));
  $('professionCards').innerHTML=Object.entries(grouped).map(([p,ss])=>{const n=ss.reduce((a,s)=>a+s.logged,0),total=ss.reduce((a,s)=>a+s.crafts,0),closed=ss.filter(s=>s.closed).length;return '<button class="profession-card '+(profession===p?'active':'')+'" data-prof="'+esc(p)+'"><strong>'+esc(p)+'</strong><small>'+fmt(n)+' / '+fmt(total)+' crafts · '+closed+'/15 stages closed</small><div class="progress-track"><span style="width:'+pct(ss.reduce((a,s)=>a+(s.closed?s.crafts:Math.min(s.crafts,s.logged)),0),total)+'%"></span></div></button>'}).join('');
  const stage=activeStage();syncDraft(stage);
  $('professionTitle').textContent=profession;$('professionSubtitle').textContent=stage.recipe+' · Tier 1 · no bombs';
  $('stageList').innerHTML=grouped[profession].map(s=>'<div role="button" tabindex="0" class="stage '+(s.id===selectedStage?'selected ':'')+(s.closed?'closed':'')+'" data-stage="'+s.id+'"><div><div class="stage-range">'+s.start+'–'+s.end+'</div><div class="stage-meta">'+(s.substitution?'Substituted':s.estimated?'Estimate':'Historical')+'</div></div><div class="stage-meta"><strong>'+s.materials.map(i=>esc(i.name)).join(' + ')+'</strong>'+s.ingredients.map(i=>esc(i.name)).join(', ')+'</div><div class="stage-right">'+fmt(s.logged)+' / '+fmt(s.crafts)+'<div class="state-label">'+(s.closed?'✓ Closed':s.logged>=s.crafts?'Estimate exceeded':'Open')+'</div></div></div>').join('');
  renderCraftForm(stage);renderDetection(stage);renderLogs();
}
function renderCraftForm(s){
  $('craftForm').innerHTML='<div class="section-heading"><div><h2>Record '+esc(s.recipe.toLowerCase())+' crafts</h2><p>'+esc(s.profession)+' · Lv. '+s.start+'–'+s.end+'</p></div></div><div class="form-body"><label for="craftCount">Number of crafts</label><input id="craftCount" type="number" min="1" max="1000000" value="'+draft.count+'"><label for="ingredient">Ingredient used</label><select id="ingredient" '+(s.substitution?'disabled':'')+'>'+s.ingredients.map(i=>'<option value="'+esc(i.key)+'" '+(draft.ingredient===i.key?'selected':'')+'>'+esc(i.name)+' ('+fmt(s.remaining[i.key])+' planned left)</option>').join('')+'<option value="" '+(!draft.ingredient?'selected':'')+'>No ingredients</option></select><label for="slots">Ingredients per craft</label><select id="slots" '+(s.substitution?'disabled':'')+'>'+Array.from({length:7},(_,i)=>'<option value="'+i+'" '+(draft.slots===i?'selected':'')+'>'+i+'</option>').join('')+'</select><div id="inputsPreview" class="inputs-preview"></div><div class="button-row"><button class="button primary" id="logCraft" '+(s.closed?'disabled':'')+'>Record crafts</button><button class="button secondary" data-close-stage="'+s.id+'">'+(s.closed?'Reopen stage':'Reached level '+s.end)+'</button></div><div class="detail">Recording crafts deducts planned inputs and adjusts manual on-hand counts. Live stock comes directly from the game. If you already reached the target, closing this stage retires its unused planned requirements.</div></div>';
  preview();
}
function preview(){if(!$('inputsPreview'))return;const s=activeStage(),count=Math.max(0,Number(draft.count)||0);let inputs=s.materials.map(i=>[i.name,i.perCraft*count,s.remaining[i.key]]);
  if(draft.ingredient&&draft.slots){const ing=s.ingredients.find(i=>i.key===draft.ingredient);if(ing)inputs.push([ing.name,draft.slots*count,s.remaining[ing.key]])}
  $('inputsPreview').innerHTML='<strong>Planned consumption</strong>'+inputs.map(i=>'<div class="input-line"><span>'+esc(i[0])+'</span><strong class="'+(i[1]>i[2]?'warning':'')+'">'+fmt(i[1])+'</strong></div>').join('');
}
function renderDetection(s){const d=state.detection;const active=d.mode!=='off',stage=active&&state.stages.find(x=>x.id===d.stage);$('detectionPanel').innerHTML='<div class="section-heading"><div><h2>Craft detection</h2><p>Optional inventory-based inference</p></div></div><div class="form-body">'+(active?'<div class="notice estimate"><strong>'+esc(d.mode==='auto'?'Auto-log is active':'Suggestions are active')+'</strong><br>'+esc(stage?.profession)+' '+stage?.start+'–'+stage?.end+' · '+esc(stage?.ingredients.find(i=>i.key===d.ingredient)?.name||'No ingredients')+' · '+d.slots+' slots</div>':'')+'<label for="detectionMode">Detection mode for this recipe</label><select id="detectionMode"><option value="suggest">Suggest matching crafts (recommended)</option><option value="auto">Automatically record exact matches</option></select><div class="button-row"><button class="button primary" id="startDetection" '+(s.closed?'disabled':'')+'>Track this recipe</button>'+(active?'<button class="button secondary" id="stopDetection">Stop</button>':'')+'</div><div class="detail">The bridge compares live inventory drops against your selected recipe. A matching loss can also be a transfer or uncompleted craft. Suggestions require confirmation; automatic logging is experimental and can be undone.</div></div>';if(active)$('detectionMode').value=d.mode;}
function renderLogs(){
 const p=state.pending;
 $('pendingPanel').innerHTML='<div class="section-heading"><div><h2>Detected craft suggestions <span class="warning">'+p.length+'</span></h2><p>Confirm that the matching inputs were actually crafted.</p></div></div>'+(p.length?p.slice().reverse().map(x=>{const s=state.stages.find(y=>y.id===x.stage);return '<div class="pending-row"><div class="log-info"><strong>'+fmt(x.count)+' '+esc(s.recipe)+' craft'+(x.count===1?'':'s')+'</strong><small>'+esc(s.profession)+' · '+s.start+'–'+s.end+' · '+new Date(x.time).toLocaleTimeString()+'</small></div><div class="button-row"><button class="button primary small" data-confirm="'+x.id+'">Confirm</button><button class="button secondary small" data-dismiss="'+x.id+'">Dismiss</button></div></div>'}).join(''):'<div class="empty-state">No pending craft matches.</div>');
 $('ledgerPanel').innerHTML='<div class="section-heading"><div><h2>Craft history</h2><p>'+fmt(state.summary.loggedCrafts)+' crafts logged · '+fmt(state.ledger.length)+' entries</p></div></div>'+(state.ledger.length?state.ledger.slice(0,100).map(x=>{const s=state.stages.find(y=>y.id===x.stage);return '<div class="log-row"><div class="log-info"><strong>'+fmt(x.count)+' × '+esc(s.recipe)+' · '+esc(s.profession)+'</strong><small>'+s.start+'–'+s.end+' · '+esc(x.source)+' · '+new Date(x.time).toLocaleString()+' · '+fmt(Object.values(x.consumed).reduce((a,b)=>a+b,0))+' inputs</small></div><button class="button secondary small" data-undo="'+x.id+'">Undo</button></div>'}).join(''):'<div class="empty-state">Crafts you record will appear here.</div>');
}
function renderConnection(){const c=state.connection;$('connectionDetail').textContent=(labels[c.status]||c.status)+(c.message?' · '+c.message:'')+(state.lastLiveAt?' · Last count '+new Date(state.lastLiveAt).toLocaleTimeString():'')+(c.path?' · '+c.path:'')}
function renderSettings(){if(document.activeElement!==$('instancePath'))$('instancePath').value=state.instance;document.querySelectorAll('input[name="mode"]').forEach(x=>x.checked=x.value===state.mode);renderConnection()}
document.addEventListener('click',async event=>{
 const el=event.target.closest('button,[data-stage]');if(!el||el.disabled)return;
 if(el.dataset.view){setView(el.dataset.view);return}
 if(el.dataset.filter){filter=el.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x.dataset.filter===filter));renderShopping();return}
 if(el.id==='completedToggle'){completedExpanded=!completedExpanded;if(filter==='completed'&&!completedExpanded){filter='all';document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x.dataset.filter===filter));}renderShopping();return}
 if(el.dataset.check){const row=state.rows.find(x=>x.key===el.dataset.check);if(row.complete)await action({action:'use_live',key:row.key},'Manual override cleared');else await action({action:'count',key:row.key,value:row.remaining},'Marked acquired');return}
 if(el.dataset.live){await action({action:'use_live',key:el.dataset.live},'Using game count');return}
 if(el.dataset.prof){profession=el.dataset.prof;selectedStage='';renderCrafting();return}
 if(el.dataset.stage){selectedStage=el.dataset.stage;renderCrafting();return}
 if(el.dataset.preset){await action({action:'preset',preset:el.dataset.preset},'Loaded bundled plan');return}
 if(el.dataset.closeStage){const s=state.stages.find(x=>x.id===el.dataset.closeStage);if(s.closed||confirm('You reached level '+s.end+'? This retires unused planned inputs for this stage. You can reopen it.'))await action({action:'close_stage',stage:s.id,closed:!s.closed},s.closed?'Stage reopened':'Stage closed; unused requirements retired');return}
 if(el.dataset.undo){if(confirm('Undo this craft record and restore its planned requirements?'))await action({action:'undo',id:el.dataset.undo},'Craft record undone');return}
 if(el.dataset.confirm){await action({action:'confirm',id:el.dataset.confirm},'Crafts recorded');return}
 if(el.dataset.dismiss){await action({action:'dismiss',id:el.dataset.dismiss},'Suggestion dismissed');return}
 switch(el.id){
 case 'importButton':$('fileInput').click();break;
 case 'exportButton':{try{const doc=await request('/api/export');const blob=new Blob([JSON.stringify(doc,null,2)+'\n'],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='shopping_list_remaining.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);toast('Remaining requirements exported')}catch(e){toast(e.message,true)}break}
 case 'connectButton':if(!$('instancePath').value.trim()){toast('Enter the Minecraft instance path.',true);break}await action({action:'connect',path:$('instancePath').value},'Instance connected; awaiting snapshot');break;
 case 'disconnectButton':await action({action:'connect',path:''},'Disconnected');break;
 case 'detectButton':{try{const r=await request('/api/discover');$('detectedPaths').innerHTML=r.paths.length?r.paths.map(p=>'<button class="detected" data-path="'+esc(p)+'">'+esc(p)+'</button>').join(''):'<div class="detail">No WynnExtras instances found automatically. Paste the instance folder path.</div>'}catch(e){toast(e.message,true)}break}
 case 'logCraft':await action({action:'log',...draft},'Crafts recorded; shopping requirements updated');break;
 case 'startDetection':{const mode=$('detectionMode').value;if(mode==='auto'&&!confirm('Experimental: exact inventory drops will automatically debit the selected recipe, including possible transfers or items moved before crafting. Use only while crafting this recipe. You can undo each log. Enable?'))break;await action({action:'detection',mode,stage:draft.stage,ingredient:draft.ingredient,slots:draft.slots},'Craft tracking started');break}
 case 'stopDetection':await action({action:'detection',mode:'off',stage:'',ingredient:'',slots:0},'Craft detection stopped');break;
 case 'resetLedger':if(confirm('Reset all craft logs and closed stages? Requirements will return to their starting quantities.'))await action({action:'reset_ledger'},'Crafting ledger reset');break;
 default:if(el.dataset.path)$('instancePath').value=el.dataset.path;
 }
});
document.addEventListener('change',async e=>{
 const el=e.target;
 if(el.dataset.count){if(el.value.trim()===''){renderShopping();return}await action({action:'count',key:el.dataset.count,value:Number(el.value)},'On-hand quantity updated');return}
 if(el.name==='mode'){await action({action:'mode',mode:el.value},'Cart source updated');return}
 if(el.id==='fileInput'){const f=el.files[0];if(!f)return;try{if(f.size>8e6)throw new Error('Cart is larger than 8 MB.');const doc=JSON.parse(await f.text());await action({action:'import',cart:doc,name:f.name},'Shopping cart imported')}catch(err){toast('Import failed: '+err.message,true)}el.value='';return}
 if(el.id==='typeFilter'||el.id==='sortFilter'){renderShopping();return}
 if(el.id==='ingredient'){draft.ingredient=el.value;draft.slots=el.value?6:0;if($('slots'))$('slots').value=draft.slots;preview();return}
 if(el.id==='slots'){draft.slots=Number(el.value);if(!draft.slots){draft.ingredient='';$('ingredient').value=''}else if(!draft.ingredient){draft.ingredient=activeStage().ingredients[0]?.key||'';$('ingredient').value=draft.ingredient}preview()}
});
document.addEventListener('input',e=>{if(e.target.id==='search')renderShopping();if(e.target.id==='craftCount'){draft.count=Number(e.target.value);preview()}});
document.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.dataset.count)e.target.blur();if((e.key==='Enter'||e.key===' ')&&e.target.dataset.stage){e.preventDefault();e.target.click()}});
poll();setInterval(poll,1800);
