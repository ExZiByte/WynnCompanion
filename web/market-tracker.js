/* Local gathering contracts and Wynnventory's read-only sell listings. */
(()=>{
  'use strict';
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=v=>Number.isFinite(v)?Math.round(v).toLocaleString():'—';
  const money=n=>{
    if(!Number.isFinite(n))return '—';
    n=Math.round(n);const le=Math.floor(n/4096),eb=Math.floor(n%4096/64),e=n%64;
    return [le?num(le)+' LE':'',eb?eb+' EB':'',e||!n?e+' E':''].filter(Boolean).join(' ');
  };
  const duration=m=>!Number.isFinite(m)?'—':m>=60?Math.floor(m/60)+'h '+Math.ceil(m%60)+'m':Math.ceil(m)+'m';
  const wiki=name=>'https://wynncraft.wiki.gg/wiki/Special:Search?search='+encodeURIComponent(name);
  async function req(url,p){
    const r=await fetch(url,p===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});
    const result=await r.json();if(!r.ok)throw Error(result.error||'Market request failed.');return result;
  }
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav'),settings=document.getElementById('settings');
    if(!main||!nav||!settings||document.getElementById('market-tracker'))return;
    const b=document.createElement('button');b.className='nav';b.dataset.view='market-tracker';b.title='Gathering contracts';
    b.innerHTML='<span class="nav-icon">◆</span> Gathering contracts';nav.append(b);
    const page=document.createElement('section');page.id='market-tracker';page.className='view wmt';page.hidden=true;
    page.innerHTML=`
      <div class="page-heading"><div><h1>Gathering contracts</h1><p>Track demand, plan gathering trips and record emeralds earned.</p></div><button class="button primary" data-wmt="new">+ Add contract</button></div>
      <div class="stat-grid">
        <div class="stat"><div class="label">Open contracts</div><strong data-wmt="active">—</strong><div class="sub">Local board</div></div>
        <div class="stat"><div class="label">Units requested</div><strong data-wmt="units">—</strong><div class="sub">Unfulfilled active orders</div></div>
        <div class="stat"><div class="label">Potential payout</div><strong class="accent" data-wmt="payout">—</strong><div class="sub">If all active orders are fulfilled</div></div>
        <div class="stat"><div class="label">Confirmed earnings</div><strong class="accent" data-wmt="earnings">—</strong><div class="sub">Recorded deliveries</div></div>
      </div>
      <div class="notice estimate">Wynnventory provides crowdsourced <strong>sell listings, not a confirmed buy-offer feed.</strong> Add a direct request or an observed in-game buy offer yourself. Verify availability before gathering or delivering; no market actions are automated.</div>
      <section class="list-panel">
        <div class="list-toolbar"><div class="tabs"><button data-wmt-tab="contracts" class="active">Contracts</button><button data-wmt-tab="market">Market reference</button><button data-wmt-tab="history">Earnings</button></div></div>
        <div data-wmt-pane="contracts">
          <div class="list-toolbar"><div class="toolbar-right">
            <input class="textfield wmt-search" type="search" data-wmt="contractSearch" aria-label="Search contracts" placeholder="Search contracts">
            <select aria-label="Contract profession" data-wmt="profession"><option value="">All professions</option><option>Mining</option><option>Woodcutting</option><option>Fishing</option><option>Farming</option><option>Ingredients / other</option></select>
            <select aria-label="Contract status" data-wmt="filter"><option value="active">Open</option><option value="all">All contracts</option><option value="completed">Completed</option><option value="expired">Expired</option><option value="cancelled">Cancelled</option></select>
            <select data-wmt="sort" aria-label="Sort contracts"><option value="payout">Highest payout</option><option value="hourly">Estimated E/hour</option><option value="ready">Closest to ready</option><option value="time">Shortest gathering time</option><option value="recent">Newest first</option></select>
          </div></div>
          <div data-wmt="contracts"></div>
        </div>
        <div data-wmt-pane="market" hidden>
          <form class="wmt-market-form" data-wmt="searchForm">
            <label>Item name<input class="textfield" data-wmt="marketName" placeholder="e.g. Oak Wood" maxlength="160"></label>
            <label>Tier<select data-wmt="marketTier"><option value="0">Any</option><option value="1">Tier 1</option><option value="2">Tier 2</option><option value="3">Tier 3</option></select></label>
            <label>Sort<select data-wmt="marketSort"><option value="timestamp_desc">Newest seen</option><option value="listing_price_asc">Lowest reported price</option><option value="listing_price_desc">Highest reported price</option></select></label>
            <button class="button primary" type="submit">Search market</button>
          </form>
          <div class="wmt-market-status"><span data-wmt="marketStatus" role="status">Search for an item to see reported sell listings.</span><label>Refresh <select data-wmt="interval"><option value="30">30 s</option><option value="60">1 min</option><option value="120">2 min</option><option value="300">5 min</option><option value="600">10 min</option><option value="1800">30 min</option><option value="3600">1 hour</option></select></label></div>
          <div data-wmt="marketRows"></div>
          <div class="wmt-pagination"><button class="button secondary small" data-wmt="prev" disabled>Previous</button><span data-wmt="page">—</span><button class="button secondary small" data-wmt="next" disabled>Next</button></div>
        </div>
        <div data-wmt-pane="history" hidden><div class="section-heading"><div><h2>Profession earnings</h2><p>Only deliveries you confirm count. Hourly rate uses deliveries with recorded gathering time.</p></div></div><div data-wmt="profEarnings"></div><div class="section-heading"><h2>Recent deliveries</h2></div><div data-wmt="history"></div></div>
      </section>`;
    main.append(page);
    const dialog=document.createElement('dialog');dialog.className='wnav-dialog wmt-dialog';
    dialog.innerHTML=`<div class="wnav-head"><h2 data-wmf="title">Add gathering contract</h2><button class="button secondary small" data-wmf="close">Close</button></div><form class="wmt-form" data-wmf="form">
      <div data-wmf="fields"></div><p class="wmt-muted" role="status" data-wmf="error"></p><button type="submit" class="button primary" data-wmf="submit">Save</button></form>`;
    document.body.append(dialog);
    const q=n=>page.querySelector('[data-wmt="'+n+'"]'), f=n=>dialog.querySelector('[data-wmf="'+n+'"]');
    let board=null,tab='contracts',boardReading=false,boardSignature='',lastBoardRead=0,modalAction=null,marketReading=false,marketQuery=null,marketData=null,marketDue=0,marketMessage='',authBusy=false;
    const status=c=>c.cancelled?'Cancelled':c.remaining===0?'Completed':c.expired?'Expired':c.needed===0?'Ready to deliver':'Open';
    function drawBoard(force=false){
      if(!board)return;
      const s=board.summary;
      q('active').textContent=num(s.active);q('units').textContent=num(s.openQuantity);q('payout').textContent=money(s.potentialPayout);q('earnings').textContent=money(s.earnings);
      if(document.activeElement!==q('interval'))q('interval').value=String(board.intervalSeconds);
      const filter=q('filter').value,term=q('contractSearch').value.trim().toLowerCase(),prof=q('profession').value,sort=q('sort').value;
      const signature=JSON.stringify([board.contracts,s,board.history,filter,term,prof,sort]);
      if(signature===boardSignature&&!force)return;boardSignature=signature;
      const rows=board.contracts.filter(c=>(!prof||c.profession===prof)&&(!term||(c.name+' '+c.buyer).toLowerCase().includes(term))&&
        (filter==='all'||filter==='active'&&c.active||filter==='completed'&&!c.remaining||filter==='expired'&&c.expired&&!!c.remaining&&!c.cancelled||filter==='cancelled'&&c.cancelled));
      rows.sort((a,b)=>sort==='hourly'?(b.estimatedHourly??-1)-(a.estimatedHourly??-1):sort==='ready'?a.needed-b.needed:sort==='time'?(a.estimatedMinutes??Infinity)-(b.estimatedMinutes??Infinity):sort==='recent'?b.createdAt-a.createdAt:b.payout-a.payout);
      q('contracts').innerHTML=rows.length?rows.map(c=>`<article class="wmt-contract ${c.active?'':'wmt-closed'}">
        <div class="wmt-contract-head"><div><div class="wmt-name"><strong>${esc(c.name)}</strong>${c.tier?' <span class="tier">'+ '★'.repeat(c.tier)+'</span>':''} <span class="wmt-tag">${esc(status(c))}</span></div>
        <span class="wmt-muted">${esc(c.profession)} · ${c.source==='direct'?'Direct request':'Observed buy offer'}${c.buyer?' · '+esc(c.buyer):''}</span>
        <span class="wmt-muted">${c.expiresAt?'Expires '+esc(new Date(c.expiresAt).toLocaleString()):'No stated expiry'} · Verified ${esc(new Date(c.verifiedAt).toLocaleString())}</span></div>
        <div class="wmt-payout"><strong>${money(c.payout)}</strong><small>${num(c.unitPrice)} E / unit</small></div></div>
        <div class="wmt-metrics"><div><small>Remaining order</small><b title="${num(c.remaining)} units${c.type==='MATERIAL'?'; '+num(Math.floor(c.remaining/64))+' full 64-item stacks + '+c.remaining%64:''}">${num(c.remaining)} <span class="wmt-muted">/ ${num(c.quantity)}</span></b></div>
        <div><small>Gathered / assigned</small><b>${num(c.gathered)} <span class="wmt-muted">· ${num(c.needed)} to go</span></b></div>
        <div><small>${c.stockLive?'Game stock*':'Cached stock*'}</small><b>${num(c.stock)}</b></div>
        <div><small>Est. E / hour</small><b>${money(c.estimatedHourly)}</b></div><div><small>Est. gather time</small><b>${duration(c.estimatedMinutes)}</b></div></div>
        <div class="progress-track"><span style="width:${Math.min(100,Math.round((c.delivered+c.gathered)/c.quantity*100))}%"></span></div>
        <div class="wmt-footer"><span class="wmt-muted">${num(c.delivered)} delivered · ${money(c.paid)} received${c.stock!=null?' · *Stock is not reserved':''}</span><div class="button-row">
        ${c.active?`<button class="button secondary small" data-wmt-action="progress" data-id="${esc(c.id)}">Progress & rate</button><button class="button primary small" data-wmt-action="deliver" data-id="${esc(c.id)}">Record delivery</button>`:''}
        ${!c.cancelled&&c.remaining?`<button class="button secondary small" data-wmt-action="verify" data-id="${esc(c.id)}">Reconfirm</button><button class="button secondary small" data-wmt-action="cancel" data-id="${esc(c.id)}">Cancel</button>`:''}
        ${c.navKey&&c.active?`<button class="button secondary small" data-wmt-action="beacon" data-id="${esc(c.id)}">Place beacon</button>`:''}
        <a class="button secondary small" href="${esc(wiki(c.name))}" target="_blank" rel="noopener noreferrer">Wiki</a><button class="button secondary small" data-wmt-action="compare" data-id="${esc(c.id)}">Market</button>
        ${!c.delivered&&!c.paid?`<button class="button secondary small" data-wmt-action="delete" data-id="${esc(c.id)}">Delete</button>`:''}
        </div></div></article>`).join(''):'<div class="empty-state">No matching contracts. Add a direct request or an observed buy offer.</div>';
      q('profEarnings').innerHTML=Object.entries(s.professions).map(([k,g])=>`<div class="wmt-history-row"><strong>${esc(k)}</strong><span>${money(g.paid)} earned</span><span>${g.hourly==null?'No timed deliveries':money(g.hourly)+' / hour'}</span></div>`).join('')||'<div class="empty-state">No recorded earnings.</div>';
      q('history').innerHTML=board.history.map(h=>`<div class="wmt-history-row"><strong>${esc(h.name)} · ×${num(h.quantity)}</strong><span>${money(h.paid)}${h.minutes?' · '+duration(h.minutes):''}</span><small>${esc(new Date(h.at).toLocaleString())}</small></div>`).join('')||'<div class="empty-state">Record a completed delivery to start your history.</div>';
    }
    async function loadBoard(){
      if(page.hidden||boardReading)return;boardReading=true;lastBoardRead=Date.now();
      try{board=await req('/api/market/board');drawBoard();}catch(e){toast(e.message,true);}finally{boardReading=false;}
    }
    function setTab(v){
      tab=v;page.querySelectorAll('[data-wmt-tab]').forEach(el=>el.classList.toggle('active',el.dataset.wmtTab===v));
      page.querySelectorAll('[data-wmt-pane]').forEach(el=>el.hidden=el.dataset.wmtPane!==v);
    }
    function drawMarket(){
      q('prev').disabled=marketReading||!marketData||marketData.page<=1;
      q('next').disabled=marketReading||!marketData||marketData.page>=marketData.totalPages;
      q('page').textContent=marketData?'Page '+num(marketData.page)+' / '+num(Math.max(1,marketData.totalPages))+' · '+num(marketData.totalItems)+' reported listings':'—';
      if(!marketData){q('marketRows').innerHTML='<div class="empty-state">Enter an item name and search the market.</div>';return;}
      q('marketRows').innerHTML=marketData.rows.length?`<div class="wmt-listing-head"><span>Item</span><span>Quantity</span><span>Reported price</span><span>Last seen</span></div>`+
        marketData.rows.map(c=>`<div class="wmt-listing"><strong>${esc(c.name)} ${c.tier?'★'.repeat(c.tier):''}<small>${esc(c.type)}</small></strong><span>${num(c.amount)}</span><span>${money(c.listingPrice)}</span><small>${c.timestamp&&Number.isFinite(Date.parse(c.timestamp))?esc(new Date(c.timestamp).toLocaleString()):'Unknown'}</small></div>`).join(''):'<div class="empty-state">No reported sale listings match this search.</div>';
    }
    function marketStatus(){
      const remaining=Math.max(0,Math.ceil((marketDue-Date.now())/1000));
      q('marketStatus').textContent=marketReading?'Reading Wynnventory…':marketMessage+(marketQuery&&marketDue?' · Refresh in '+remaining+'s':'');
    }
    async function loadMarket(query){
      if(marketReading)return;marketReading=true;marketQuery=query;q('prev').disabled=q('next').disabled=true;marketStatus();
      const interval=board?.intervalSeconds||120;
      try{
        const params=new URLSearchParams(query);
        marketData=await req('/api/market/listings?'+params.toString());
        marketMessage=(marketData.stale?'STALE · '+marketData.warning+' · ':'')+'Sell listings last read '+new Date(marketData.checked).toLocaleTimeString()+'. Reported prices are not buy offers.';
        marketDue=Date.now()+interval*1000;
      }catch(e){marketData=null;marketMessage=e.message;marketDue=Date.now()+Math.max(30,interval)*1000;}
      finally{marketReading=false;drawMarket();marketStatus();}
    }
    q('searchForm').addEventListener('submit',e=>{e.preventDefault();loadMarket({name:q('marketName').value,tier:q('marketTier').value,sort:q('marketSort').value,page:1});});
    for(const [k,delta] of [['prev',-1],['next',1]])q(k).addEventListener('click',()=>{if(marketData&&marketQuery&&!marketReading)loadMarket({...marketQuery,page:marketData.page+delta});});
    q('interval').addEventListener('change',async()=>{try{board=await req('/api/market/board',{action:'interval',seconds:Number(q('interval').value)});marketDue=Date.now()+board.intervalSeconds*1000;drawBoard();}catch(e){toast(e.message,true);}});
    for(const k of ['contractSearch','profession','filter','sort'])q(k).addEventListener(k==='contractSearch'?'input':'change',()=>drawBoard(true));
    const input=(name,title,initial,min,max)=>`<label>${title}<input class="textfield" name="${name}" type="number" min="${min}" max="${max}" step="1" value="${initial}" required></label>`;
    function openModal(kind,c=null){
      modalAction={kind,c};f('error').textContent='';f('title').textContent={add:'Add gathering contract',progress:'Gathering progress & rate',deliver:'Record completed delivery',verify:'Reconfirm outstanding offer'}[kind];f('submit').textContent=kind==='deliver'?'Confirm recorded delivery':'Save';
      const catalog=[...new Set((board?.catalog||[]).map(x=>x.name))];
      f('fields').innerHTML=kind==='add'?`
        <label>Item name<input class="textfield" name="name" list="wmt-catalog" required maxlength="160" placeholder="Start typing an item"><datalist id="wmt-catalog">${catalog.map(n=>'<option value="'+esc(n)+'"></option>').join('')}</datalist></label>
        <div class="form-grid"><label>Item type<select name="type"><option value="MATERIAL">Material</option><option value="INGREDIENT">Ingredient</option></select></label><label>Material tier<select name="tier"><option value="1">Tier 1</option><option value="2">Tier 2</option><option value="3">Tier 3</option></select></label>
        <label>Source<select name="source"><option value="direct">Direct request</option><option value="observed">Observed buy offer</option></select></label><label>Buyer / reference<input class="textfield" name="buyer" maxlength="80" placeholder="Player or order reference"></label>
        ${input('quantity','Requested quantity',64,1,1000000)}${input('unitPrice','Agreed emeralds per unit',1,1,1000000)}
        ${input('rate','Gathering units per minute (0 = unknown)',0,0,100000)}${input('validMinutes','Valid for minutes (0 = direct request only)',30,0,10080)}</div>
        <p class="wmt-muted">Use the actual offer amount, not Wynnventory's sell price. Observed orders can change or fill while you gather.</p>`:
      kind==='progress'?`<p>${esc(c.name)} · ${num(c.remaining)} still requested</p><div class="form-grid">${input('gathered','Units gathered or assigned',c.gathered,0,c.remaining)}${input('rate','Units gathered per minute (0 = unknown)',c.rate,0,100000)}</div>${c.stock!=null?`<button type="button" class="button secondary small" data-wmf="stock">Use ${num(Math.min(c.stock,c.remaining))} tracked stock</button>`:''}<p class="wmt-muted">Tracked stock may be cached, incomplete, or needed by other contracts. Only assign items you intend to deliver.</p>`:
      kind==='deliver'?`<p>${esc(c.name)} · record this only after the trade actually completes.</p><div class="form-grid">${input('quantity','Units actually delivered',Math.min(c.remaining,c.gathered||c.remaining),1,c.remaining)}${input('paid','Emeralds actually received',Math.min(c.remaining,c.gathered||c.remaining)*c.unitPrice,0,1000000000000)}${input('minutes','Gathering minutes for these units (0 = untracked)',0,0,10080)}</div><p class="wmt-muted">Confirm the actual payment, including any differences from the original offer. This does not post or execute a trade.</p>`:
      `<p>Confirm you checked ${esc(c.name)} is still requested at ${num(c.unitPrice)} E/unit for ${num(c.remaining)} units.</p>${input('validMinutes','Valid for another (minutes)',30,1,10080)}`;
      const fields=f('fields'),form=f('form'),stock=f('stock');
      if(stock)stock.addEventListener('click',()=>{form.elements.gathered.value=String(Math.min(c.stock,c.remaining));});
      if(kind==='deliver')form.elements.quantity.addEventListener('input',()=>{form.elements.paid.value=String(Number(form.elements.quantity.value)*c.unitPrice);});
      if(kind==='add')form.elements.type.addEventListener('change',()=>{form.elements.tier.disabled=form.elements.type.value==='INGREDIENT';});
      dialog.showModal();
    }
    f('close').addEventListener('click',()=>dialog.close());
    f('form').addEventListener('submit',async e=>{
      e.preventDefault();if(!modalAction)return;
      const {kind,c}=modalAction,p={action:kind,...Object.fromEntries(new FormData(f('form')))};
      if(c)p.id=c.id;if(kind==='add'&&p.type==='INGREDIENT')p.tier=0;
      f('submit').disabled=true;
      try{board=await req('/api/market/board',p);dialog.close();drawBoard(true);toast(kind==='deliver'?'Delivery recorded.':'Contract saved.');}
      catch(err){f('error').textContent=err.message;}finally{f('submit').disabled=false;}
    });
    q('new').addEventListener('click',()=>openModal('add'));
    page.addEventListener('click',async e=>{
      const tb=e.target.closest('[data-wmt-tab]');if(tb){setTab(tb.dataset.wmtTab);return;}
      const button=e.target.closest('[data-wmt-action]');if(!button)return;
      const c=board?.contracts.find(x=>x.id===button.dataset.id);if(!c)return;
      const k=button.dataset.wmtAction;
      if(['progress','deliver','verify'].includes(k)){openModal(k,c);return;}
      if(k==='beacon'){if(typeof window.wynnOpenGatheringLocation==='function')window.wynnOpenGatheringLocation({key:c.navKey,name:c.name});else toast('Navigation bridge unavailable.',true);return;}
      if(k==='compare'){setTab('market');q('marketName').value=c.name;q('marketTier').value=String(c.tier);loadMarket({name:c.name,tier:c.tier,sort:q('marketSort').value,page:1});return;}
      if(['cancel','delete'].includes(k)&&confirm(k==='cancel'?'Cancel this local contract?':'Delete this unfulfilled local contract?')){
        try{board=await req('/api/market/board',{action:k,id:c.id});drawBoard(true);}catch(err){toast(err.message,true);}
      }
    });
    const auth=document.createElement('section');auth.className='list-panel settings-card wmt-auth';
    auth.innerHTML=`<h2>Wynnventory API authentication</h2><p>Independent read-only key for market reference. The key is saved only on the local server.</p><div class="notice estimate" data-wmk="status">Checking configuration…</div><label>Wynnventory API key<input class="textfield" data-wmk="key" type="password" autocomplete="off" spellcheck="false" placeholder="Paste your Wynnventory API key"></label>
      <div class="button-row"><button class="button secondary" data-wmk="test">Test key</button><button class="button primary" data-wmk="save">Test and save</button><button class="button secondary" data-wmk="remove">Remove</button></div><p role="status" data-wmk="message"></p><a href="https://wynnventory.com/developer/api-key" target="_blank" rel="noopener noreferrer">Generate a Wynnventory developer key</a>`;
    (settings.querySelector('.settings-grid')||settings).append(auth);
    const a=n=>auth.querySelector('[data-wmk="'+n+'"]');
    function showAuth(s){a('status').textContent=(s.authenticated?'Authenticated':s.configured?'Key saved · awaiting validation':'No key configured')+(s.warning?' · '+s.warning:'')+(s.cooldownSeconds?' · Cooldown '+s.cooldownSeconds+'s':'');a('remove').disabled=!s.configured;}
    let authRead=0;
    async function loadAuth(){if(authBusy)return;authRead=Date.now();try{showAuth(await req('/api/market/auth'));}catch(e){a('status').textContent=e.message;}}
    for(const k of ['test','save','remove'])a(k).addEventListener('click',async()=>{
      if(authBusy)return;authBusy=true;for(const x of ['test','save','remove'])a(x).disabled=true;
      a('message').textContent=k==='remove'?'Removing key…':'Validating key…';
      try{const s=await req('/api/market/auth',{action:k,...(k==='remove'?{}:{key:a('key').value})});showAuth(s);a('message').textContent=s.message;if(k!=='test'){a('key').value='';marketData=null;marketQuery=null;marketDue=0;marketMessage='Search for an item to see reported sell listings.';drawMarket();marketStatus();}}
      catch(e){a('message').textContent=e.message;}
      finally{authBusy=false;a('test').disabled=a('save').disabled=false;loadAuth();}
    });
    const previous=setView;
    setView=function(v){
      if(v!=='market-tracker'){const r=previous(v);if(v==='settings')loadAuth();return r;}
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(el=>el.hidden=el.id!==v);document.querySelectorAll('.nav').forEach(el=>el.classList.toggle('active',el.dataset.view===v));document.getElementById('breadcrumb').textContent='Gathering contracts';window.scrollTo({top:0});loadBoard();
    };
    setInterval(()=>{
      if(!page.hidden){if(Date.now()-lastBoardRead>=5000)loadBoard();if(tab==='market'&&marketQuery){if(Date.now()>=marketDue&&!marketReading)loadMarket(marketQuery);marketStatus();}}
      if(!settings.hidden&&Date.now()-authRead>5000)loadAuth();
    },1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
