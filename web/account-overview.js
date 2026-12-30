/* One account, all characters. No new external API calls; snapshots are user-confirmed. */
(()=>{
  'use strict';
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav');
    if(!main||!nav||document.getElementById('account-overview'))return;
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const num=v=>Number.isSafeInteger(v)?v.toLocaleString():'—';
    const date=v=>v?new Date(v).toLocaleString():'Not captured';
    const label=v=>String(v||'').toLowerCase().replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
    const btn=document.createElement('button');btn.className='nav';btn.dataset.view='account-overview';btn.title='Account overview';btn.innerHTML='<span class="nav-icon">▦</span> Account overview';nav.append(btn);
    const page=document.createElement('section');page.id='account-overview';page.className='view wao';page.hidden=true;
    page.innerHTML=`
      <div class="page-heading"><div><h1>Account overview</h1><p data-wao="subtitle">Your characters at a glance.</p></div><button class="button secondary" data-wao="refresh">Refresh local view</button></div>
      <div class="stat-grid wao-stats"><div class="stat"><div class="label">Characters</div><strong data-wao="characters">—</strong><div class="sub">On the synced account</div></div><div class="stat"><div class="label">Crafting at 117+</div><strong data-wao="crafting">—</strong><div class="sub">Recipe unlocks across characters</div></div><div class="stat"><div class="label">Inventories captured</div><strong data-wao="captured">—</strong><div class="sub">Last confirmed character snapshots</div></div><div class="stat"><div class="label">Shared bank stock</div><strong data-wao="shared">—</strong><div class="sub" data-wao="shared-detail">Tracked crafting items only</div></div></div>
      <div class="notice estimate" data-wao="profile" role="status">Waiting for the profile sync…</div>
      <div class="wao-character-grid" data-wao="cards"></div>
      <section class="list-panel">
        <div class="section-heading"><div><h2>Capture in-game storage</h2><p>Log into a character and wait for the API and bridge to update. Confirm which account and character are actually in Minecraft.</p></div></div>
        <div class="wao-capture">
          <div data-wao="current">Waiting for live counts…</div>
          <div class="wao-capture-actions"><label class="wao-check"><input type="checkbox" data-wao="confirm"> <span data-wao="confirm-text">I confirm this is the account and character currently in-game.</span></label><button class="button primary" data-wao="capture" disabled>Capture storage</button></div>
          <div class="detail" data-wao="capture-reason"></div>
        </div>
      </section>
      <section class="list-panel">
        <div class="section-heading"><div><h2>Tracked item finder</h2><p>Find crafting materials and ingredients in captured inventories and WynnExtras' cached banks. Equipment and untracked items are not exported by the current bridge.</p></div></div>
        <div class="notice estimate wao-notice">Bank quantities are last-known cache values; any unvisited pages or untracked items may be missing. Shared bank is stored once. The legacy bridge does not identify character-bank owners or page numbers, so those counts remain separate. Counts from different capture times are not a live account total.</div>
        <div class="wao-toolbar"><label>Search<input class="textfield" type="search" data-wao="search" placeholder="Find any tracked item…" autocomplete="off"></label><label>Storage<select data-wao="location"><option value="saved">All captured storage</option><option value="current">Current bridge (unassigned)</option></select></label><label>Type<select data-wao="type"><option value="all">All tracked types</option><option value="MATERIAL">Materials</option><option value="INGREDIENT">Ingredients</option></select></label><label class="wao-check"><input type="checkbox" data-wao="zero"> Include zero counts</label></div>
        <div data-wao="items"></div>
        <div class="wao-page"><button class="button secondary small" data-wao="prev">Previous</button><span data-wao="page">—</span><button class="button secondary small" data-wao="next">Next</button></div>
      </section>`;
    main.append(page);
    const q=k=>page.querySelector('[data-wao="'+k+'"]');
    let report=null,reading=false,saving=false,lastPoll=0,pageNum=1,confirmationKey='';
    function confirmed(){return report?.playerUuid+'|'+report?.activeCharacter+'|'+report?.current?.timestamp;}
    function enableCapture(){q('capture').disabled=saving||!report||Boolean(report.captureReason)||!q('confirm').checked;}
    function card(c){
      const labelName=c.nickname||c.reskin||label(c.type)||'Character';
      const profs=report.craftingProfessions||[], done=c.completion||{};
      const inv=c.inventory;
      const prog=c.craftingUnlocked==null?'—':num(c.craftingUnlocked)+' / '+profs.length;
      return `<article class="wao-character"><div class="wao-card-head"><div><h2>${esc(labelName)}</h2><small>${esc(label(c.type))} · ${esc(c.uuid.slice(0,8))}</small></div><div class="wao-level"><strong>${num(c.combatLevel)}</strong><small>Combat</small></div></div>
        <div class="wao-caption">${c.active?'<span class="wao-active">API-active character</span>':'<span>Other character</span>'}</div>
        <div class="wao-card-grid"><div><small>Crafting at 117+</small><strong>${prog}</strong></div><div><small>Quests completed</small><strong>${num(done.quests)}</strong></div><div><small>Caves / discoveries</small><strong>${num(done.caves)} / ${num(done.discoveries)}</strong></div><div><small>World events / lootruns</small><strong>${num(done.worldEvents)} / ${num(done.lootruns)}</strong></div><div><small>Raids / dungeons</small><strong>${num(done.raids)} / ${num(done.dungeons)}</strong></div></div>
        <details><summary>Profession levels</summary><div class="wao-prof">${profs.map(k=>'<span>'+esc(label(k))+'</span><strong>'+num(c.professions?.[k]?.level)+'</strong>').join('')}${(report.gatheringProfessions||[]).map(k=>'<span>'+esc(label(k))+'</span><strong>'+num(c.gathering?.[k]?.level)+'</strong>').join('')}</div></details>
        <div class="wao-stocks"><div><small>Tracked inventory units</small><strong>${num(inv?.inventory)}</strong><small>${esc(date(inv?.timestamp))}</small></div><div><small>Tracked item types</small><strong>${num(inv?.trackedTypes)}</strong><small>In the bridge export</small></div></div>
        ${inv?`<div class="button-row"><button class="button secondary small" data-wao-filter="${esc(c.uuid)}:inventory">Inventory</button></div>`:''}
      </article>`;
    }
    function drawItems(){
      const loc=q('location').value||'saved',term=q('search').value.trim().toLowerCase(),type=q('type').value||'all';
      const locations=(report?.locations||[]).filter(l=>loc==='current'?l.id.startsWith('current:'):loc==='saved'?!l.id.startsWith('current:'):l.id===loc);
      const grouped=new Map();
      for(const l of locations)for(const r of l.rows){
        if(!Number.isSafeInteger(r.count)||(!q('zero').checked&&r.count===0)||(type!=='all'&&r.type!==type)||!((r.name+' '+r.key).toLowerCase().includes(term)))continue;
        if(!grouped.has(r.key))grouped.set(r.key,{name:r.name,type:r.type,tier:r.tier,places:[]});
        grouped.get(r.key).places.push({label:l.label,count:r.count,timestamp:l.timestamp,partial:l.bankIncomplete});
      }
      const rows=[...grouped.values()].sort((a,b)=>a.name.localeCompare(b.name)||a.tier-b.tier);
      const size=40,pages=Math.max(1,Math.ceil(rows.length/size));pageNum=Math.max(1,Math.min(pageNum,pages));
      q('prev').disabled=pageNum<=1;q('next').disabled=pageNum>=pages;q('page').textContent=rows.length+' tracked items · Page '+pageNum+' / '+pages;
      q('items').innerHTML=rows.length?rows.slice((pageNum-1)*size,pageNum*size).map(r=>`<div class="wao-item"><div><strong>${esc(r.name)}</strong><small>${esc(label(r.type))}${r.type==='MATERIAL'?' · Tier '+r.tier:''}</small></div><div>${r.places.map(l=>`<div class="wao-place"><div>${esc(l.label)}<small>${l.partial?'Partial cache · ':''}${esc(date(l.timestamp))}</small></div><strong>${num(l.count)}</strong></div>`).join('')}</div></div>`).join(''):'<div class="empty-state">'+(locations.length?'No matching tracked stock.':'No captured storage yet. Capture a character above, or select Current bridge.')+'</div>';
    }
    function draw(){
      const chars=report.characters||[], active=chars.find(c=>c.active), current=report.current;
      q('subtitle').textContent=(report.username?report.username+' · ':'')+'Your characters at a glance.';
      q('characters').textContent=report.playerUuid?num(chars.length):'—';
      const known=chars.filter(c=>c.craftingUnlocked!=null);
      q('crafting').textContent=known.length?num(known.reduce((a,c)=>a+c.craftingUnlocked,0))+' / '+num(known.length*(report.craftingProfessions||[]).length):'—';
      q('captured').textContent=chars.length?num(chars.filter(c=>c.inventory).length)+' / '+num(chars.length):'—';
      q('shared').textContent=num(report.shared?.accountBank);
      q('shared-detail').textContent=report.shared?(report.shared.bankIncomplete?'Partial cache · ':'Cached · ')+date(report.shared.timestamp):'Not captured · tracked items only';
      q('profile').textContent=report.profileError?'Last known profile · '+report.profileError:report.profilePaused?'Profile sync paused · '+date(report.profileChecked):report.profileChecked?'Profile synced '+date(report.profileChecked)+' · API-active is the last reported character, not a live login verification.':'Enter the player username in the profile settings to load every character.';
      // Avoid replacing open profession disclosures on each background poll.
      const opened=new Set([...q('cards').querySelectorAll?.('details[open]')||[]].map(x=>x.closest('article')?.dataset?.character));
      q('cards').innerHTML=chars.length?chars.map(c=>card(c).replace('class="wao-character"', 'class="wao-character" data-character="'+esc(c.uuid)+'"').replace('<details>',opened.has(c.uuid)?'<details open>':'<details>')).join(''):'<div class="empty-state">No character data available.</div>';
      q('current').innerHTML=current?`<div class="wao-current-grid"><div><small>Inventory</small><strong>${num(current.inventory)}</strong></div><div><small>Account bank</small><strong>${num(current.accountBank)}</strong></div><div><small>Character bank</small><strong>${num(current.characterBank)}</strong></div><div><small>Other / unclassified</small><strong>${num(current.miscBucket)}</strong></div></div><small>${num(current.trackedTypes)} tracked item types · Snapshot ${esc(date(current.timestamp))}${current.bankIncomplete?' · Partial bank cache':''}</small>`:esc(report.bridgeMessage||'No live bridge counts.');
      q('confirm-text').textContent=active?'I confirm I am playing '+(report.username||'this account')+' / '+active.label+' right now.':'I confirm the account and API-active character are currently in-game.';
      const key=confirmed();if(key!==confirmationKey){q('confirm').checked=false;confirmationKey=key;}
      q('capture-reason').textContent=report.captureReason||'Inventory snapshot is captured separately for this character. The bank caches are updated once for the account. Character-bank ownership is unknown in the current bridge.';
      q('confirm').disabled=Boolean(report.captureReason);enableCapture();
      const prior=q('location').value||((report.locations||[]).some(l=>!l.id.startsWith('current:'))?'saved':'current');
      q('location').innerHTML='<option value="saved">All captured storage</option><option value="current">Current bridge (unassigned)</option>'+(report.locations||[]).map(l=>'<option value="'+esc(l.id)+'">'+esc(l.label)+'</option>').join('');
      q('location').value=['saved','current',...(report.locations||[]).map(l=>l.id)].includes(prior)?prior:'saved';
      drawItems();
    }
    async function load(){
      if(page.hidden||reading||saving)return;reading=true;lastPoll=Date.now();
      try{const r=await fetch('/api/account-overview',{cache:'no-store'});if(!r.ok)throw Error('Account overview unavailable.');const fresh=await r.json();report=fresh;draw();}
      catch(e){q('profile').textContent=e.message+' · Existing results may be stale.';report=null;enableCapture();}
      finally{reading=false;}
    }
    q('refresh').addEventListener('click',load);
    q('confirm').addEventListener('change',enableCapture);
    q('capture').addEventListener('click',async()=>{
      if(q('capture').disabled||!report)return;
      const body={character:report.activeCharacter,playerUuid:report.playerUuid,timestamp:report.current.timestamp,confirm:true};
      saving=true;enableCapture();
      try{const r=await fetch('/api/account-overview/capture',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(data.error||'Capture failed.');toast(data.message);}
      catch(e){toast(e.message,true);}
      finally{saving=false;q('confirm').checked=false;enableCapture();load();}
    });
    for(const k of ['search','location','type','zero'])q(k).addEventListener(k==='search'?'input':'change',()=>{pageNum=1;drawItems();});
    q('prev').addEventListener('click',()=>{pageNum--;drawItems();});q('next').addEventListener('click',()=>{pageNum++;drawItems();});
    page.addEventListener('click',e=>{const b=e.target.closest('[data-wao-filter]');if(!b||b.disabled)return;q('location').value=b.dataset.waoFilter;pageNum=1;drawItems();q('search').focus();});
    const previous=setView;
    setView=function(v){
      if(v!=='account-overview')return previous(v);
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));document.getElementById('breadcrumb').textContent='Account overview';window.scrollTo({top:0});load();
    };
    setInterval(()=>{if(!page.hidden&&Date.now()-lastPoll>=10000)load();},1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
