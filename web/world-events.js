/* World event schedules and local-only Wynncraft token settings. */
(()=>{
  'use strict';
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav'),settings=document.getElementById('settings');
    if(!main||!nav||!settings||document.getElementById('world-events'))return;
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const num=v=>Number.isSafeInteger(v)?v.toLocaleString():'—';
    const countdown=ms=>{if(!Number.isFinite(ms))return '—';let s=Math.max(0,Math.ceil(ms/1000));return Math.floor(s/60)+'m '+String(s%60).padStart(2,'0')+'s';};
    const b=document.createElement('button');b.className='nav';b.dataset.view='world-events';b.title='World events';b.innerHTML='<span class="nav-icon">◷</span> World events';nav.append(b);
    const page=document.createElement('section');page.id='world-events';page.className='view wwe';page.hidden=true;
    page.innerHTML=`<div class="page-heading"><div><h1>World events</h1><p>Scheduled starts and event locations</p></div><div class="wwe-interval"><label for="wwe-interval">API sync</label><select data-wwe="interval" id="wwe-interval"><option value="120">2 minutes</option><option value="180">3 minutes</option><option value="300">5 minutes</option><option value="600">10 minutes</option><option value="1800">30 minutes</option><option value="3600">60 minutes</option></select></div></div>
    <div class="notice estimate" data-wwe="status">Waiting for Wynncraft schedule…</div>
    <div class="stat-grid"><div class="stat"><div class="label">Upcoming events</div><strong data-wwe="upcoming">—</strong><div class="sub">Next visible 15 min</div></div><div class="stat"><div class="label">Next scheduled start</div><strong data-wwe="next">—</strong><div class="sub" data-wwe="next-name"></div></div><div class="stat"><div class="label">Next API refresh</div><strong data-wwe="refresh">—</strong><div class="sub">Server cache: 2 minutes</div></div></div>
    <section class="list-panel"><div class="section-heading"><div><h2>Event schedule</h2><p>Schedules indicate starts, not confirmed live events.</p></div><div class="wwe-tools"><select data-wwe="filter" aria-label="Event schedule filter"><option value="upcoming">Upcoming</option><option value="all">All events</option></select><input class="textfield" type="search" data-wwe="search" placeholder="Search events" aria-label="Search world events"></div></div><div data-wwe="list"></div></section>`;
    main.append(page);
    const q=n=>page.querySelector('[data-wwe="'+n+'"]');
    let report=null,reading=false,lastRead=0,lastPoll=0,lastSignature='',open=new Set();
    const coords=p=>p?[p.x,p.y,p.z].join(', '):'Unavailable';
    function timing(e){return e.schedule==null?'No visible schedule':e.schedule<=Date.now()?'Start time passed':countdown(e.schedule-Date.now());}
    function draw(){
      const data=report?.data;
      if(!Array.isArray(data)){q('list').innerHTML='<div class="empty-state">Waiting for schedule data.</div>';return;}
      const query=q('search').value.toLowerCase().trim(), only=q('filter').value!=='all';
      const rows=data.filter(e=>(!only||(e.schedule!=null&&e.schedule>Date.now()))&&e.name.toLowerCase().includes(query));
      rows.sort((a,b)=>(a.schedule??Infinity)-(b.schedule??Infinity)||a.name.localeCompare(b.name));
      q('list').innerHTML=rows.length?rows.map(e=>`<details class="wwe-event" data-wwe-id="${esc(e.id)}" ${open.has(e.id)?'open':''}>
      <summary><div><strong>${esc(e.name)}</strong><span class="wwe-muted">Lv. ${num(e.level)} · ${esc(e.difficulty||'Unknown difficulty')} · ${esc(e.length||'Unknown length')}</span></div><div class="wwe-time"><strong data-wwe-time="${esc(e.id)}">${esc(timing(e))}</strong><span class="wwe-muted">${e.schedule!=null?esc(new Date(e.schedule).toLocaleTimeString()):'Outside the visible window'}</span></div></summary>
      <div class="wwe-expanded"><div><strong>Requirements</strong><p>${e.requirements.length?e.requirements.map(r=>esc(r.type.replace(/_/g,' '))+' '+esc(r.value)).join(' · '):'None listed'}</p></div>
      <div><strong>Locations</strong>${e.locations.length?e.locations.map((l,i)=>`<div class="wwe-location"><div>Event: <code>${esc(coords(l.event))}</code><small>Spawn: ${esc(coords(l.spawn))} · Reward: ${esc(coords(l.reward))}</small></div><button class="button secondary small" data-wwe-copy="${esc(e.id)}" data-index="${i}">Copy</button><button class="button primary small" data-wwe-beacon="${esc(e.id)}" data-index="${i}">Place beacon</button></div>`).join(''):'<p>No location provided.</p>'}</div>
      <div><strong>Rewards by level</strong><p>${Object.entries(e.rewards).sort((a,b)=>Number(a[0])-Number(b[0])).map(([k,v])=>'Lv. '+esc(k)+': '+v.map(esc).join(', ')).join('<br>')||'Not listed'}</p></div></div></details>`).join(''):'<div class="empty-state">No matching events in the visible window. Select All events to browse the catalog.</div>';
      q('list').querySelectorAll('details').forEach(el=>el.addEventListener('toggle',()=>{if(el.open)open.add(el.dataset.wweId);else open.delete(el.dataset.wweId);}));
    }
    function tick(){
      if(page.hidden)return;
      const data=report?.data,now=Date.now();
      if(Array.isArray(data)){
        const upcoming=data.filter(e=>e.schedule!=null&&e.schedule>now).sort((a,b)=>a.schedule-b.schedule);
        q('upcoming').textContent=num(upcoming.length);q('next').textContent=upcoming.length?countdown(upcoming[0].schedule-now):'—';
        q('next-name').textContent=upcoming[0]?.name||'No scheduled start visible';
        q('list').querySelectorAll('[data-wwe-time]').forEach(el=>{const e=data.find(x=>x.id===el.dataset.wweTime);if(e)el.textContent=timing(e);});
        // Remove expired rows from Upcoming without touching the API.
        const signature=upcoming.map(e=>e.id).join('|');if(lastSignature!==signature){lastSignature=signature;draw();}
      }
      q('refresh').textContent=report?.busy?'Syncing…':report?countdown(report.nextInMs-(now-lastRead)):'—';
      if(now-lastPoll>3000)load();
    }
    async function load(){
      if(page.hidden||reading)return;reading=true;lastPoll=Date.now();
      try{
        const r=await fetch('/api/world-events',{cache:'no-store'});if(!r.ok)throw Error();
        const fresh=await r.json(),changed=!report||fresh.version!==report.version||Boolean(fresh.data)!==Boolean(report.data);
        report=fresh;lastRead=Date.now();
        if(document.activeElement!==q('interval'))q('interval').value=String(fresh.intervalSeconds);
        q('status').textContent=fresh.error?fresh.error:fresh.checked?'Last API read '+new Date(fresh.checked).toLocaleTimeString()+' · Schedule only includes the next visible 15 minutes.':'Retrieving schedule…';
        if(changed)draw();tick();
      }catch(_){q('status').textContent='Local dashboard unavailable. Scheduled data may be stale.';}finally{reading=false;}
    }
    async function post(path,p){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed.');return d;}
    q('filter').addEventListener('change',draw);q('search').addEventListener('input',draw);
    q('interval').addEventListener('change',async()=>{try{await post('/api/world-events/settings',{intervalSeconds:Number(q('interval').value)});load();}catch(e){toast(e.message,true);}});
    page.addEventListener('click',async e=>{
      const button=e.target.closest('[data-wwe-copy],[data-wwe-beacon]');if(!button)return;e.preventDefault();
      const id=button.dataset.wweCopy||button.dataset.wweBeacon,event=report?.data?.find(x=>x.id===id),i=Number(button.dataset.index);
      if(!event?.locations[i])return;
      try{
        if(button.dataset.wweCopy){await navigator.clipboard.writeText(coords(event.locations[i].event));toast('Coordinates copied.');}
        else {button.disabled=true;await post('/api/world-events/beacon',{event:id,location:i});toast('World event beacon queued.');}
      }catch(err){toast(err.message,true);}finally{button.disabled=false;}
    });
    // Auth settings: token input is never prefilled from local storage or state.
    const auth=document.createElement('section');auth.className='panel settings-card wwe-auth';
    auth.innerHTML=`<h2>Wynncraft API authentication</h2><p>Optional token · stored only by the local server</p><div class="notice estimate" data-wau="status">Guest mode</div><label for="wau-token">API token</label><input id="wau-token" class="textfield" data-wau="token" type="password" autocomplete="off" spellcheck="false" placeholder="Paste your Wynncraft token"><div class="button-row"><button class="button secondary" data-wau="test">Test authentication</button><button class="button primary" data-wau="save">Test and save</button><button class="button secondary" data-wau="remove">Remove token</button></div><p class="wwe-muted" data-wau="message" role="status"></p><a href="https://wynncraft.com/account/dashboard?section=dev" target="_blank" rel="noopener noreferrer">Create your own API token</a><details class="wwe-buckets"><summary>Rate-limit buckets</summary><div data-wau="rates"></div></details>`;
    (settings.querySelector('.settings-grid')||settings).append(auth);
    const a=n=>auth.querySelector('[data-wau="'+n+'"]');
    function drawAuth(s){
      if(!s)return;
      a('status').textContent=(s.mode==='authenticated'?'Authenticated':s.configured?'Token saved · awaiting confirmation':'Guest mode')+(s.warning?' · '+s.warning:'');
      a('remove').disabled=!s.configured;
      a('rates').innerHTML=Object.entries(s.buckets||{}).map(([bucket,r])=>`<div class="wwe-rate"><strong>${esc(bucket)}</strong><span>${r?.remaining!=null&&(!r.resetAt||r.resetAt>Date.now())?num(r.remaining)+' / '+num(r.limit):'—'}${r?.resetAt>Date.now()?' · '+countdown(r.resetAt-Date.now()):''}</span><small>${r?.observedAt?'Last observed '+esc(new Date(r.observedAt).toLocaleTimeString()):'No requests observed'}</small></div>`).join('');
    }
    let authBusy=false;
    for(const k of ['test','save','remove'])a(k).addEventListener('click',async()=>{
      if(authBusy)return;authBusy=true;
      for(const x of ['test','save','remove'])a(x).disabled=true;
      a('message').textContent=k==='remove'?'Removing token…':'Testing with Wynncraft…';
      try{
        const data=await post('/api/wynn-auth',{action:k,...(k==='remove'?{}:{token:a('token').value})});
        if(k!=='test')a('token').value='';
        a('message').textContent=data.message;drawAuth(data);
      }catch(err){a('message').textContent=err.message;}
      finally{authBusy=false;for(const x of ['test','save','remove'])a(x).disabled=false;}
    });
    const previous=setView;
    setView=function(v){
      if(v!=='world-events')return previous(v);
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));document.getElementById('breadcrumb').textContent='World events';window.scrollTo({top:0});load();
    };
    setInterval(()=>{tick();if(!settings.hidden&&!authBusy&&typeof state!=='undefined')drawAuth(state?.wynnApi);},1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
