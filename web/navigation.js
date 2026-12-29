/* Locate items in the expanded craft brackets without changing the core dashboard. */
(() => {
  'use strict';
  const getState = () => typeof state !== 'undefined' ? state : null;
  const make = (tag, cls, str) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (str !== undefined) el.textContent = str;
    return el;
  };
  const wiki = item => 'https://wynncraft.wiki.gg/wiki/Special:Search?search=' + encodeURIComponent(item);
  const dialog = make('dialog', 'wnav-dialog');
  dialog.innerHTML = `
    <div class="wnav-head"><div><h2 data-n="title">Gathering locations</h2><p data-n="subtitle">Best farming spot is preselected when available. Choose another location at any time.</p></div><button type="button" class="button secondary small" data-n="close" aria-label="Close">Close</button></div>
    <div class="wnav-body"><div class="wnav-status" data-n="status" role="status" aria-live="polite"></div>
    <div data-n="warning" class="wnav-warning" hidden></div>
    <p data-n="ranking" class="wnav-note" hidden></p>
    <label class="wnav-search" data-n="searchWrap" hidden>Find an exact location <input data-n="search" type="search" placeholder="Mob name or X, Y, Z coordinates"></label>
    <div data-n="results" class="wnav-results"></div><button type="button" class="button secondary small" data-n="more" hidden>Show more locations</button>
    <p data-n="selection" class="wnav-note"></p>
    <div class="wnav-buttons"><button type="button" class="button primary" data-n="place" disabled>Place selected beacon</button><button type="button" class="button secondary" data-n="best" hidden>Place best beacon</button><button type="button" class="button secondary" data-n="nearest" hidden>Place closest beacon</button></div>
    <details class="wnav-manual"><summary>Enter coordinates manually</summary><div class="wnav-coords"><label>X <input data-n="x" type="number" step="1"></label><label>Y <input data-n="y" type="number" step="1"></label><label>Z <input data-n="z" type="number" step="1"></label></div><button type="button" class="button secondary" data-n="manual">Place manual beacon</button></details>
    <p class="wnav-note">Replaces the active temporary Wynntils compass target. Permanent saved map waypoints are not changed. Distance is straight-line horizontal distance, not a walking route.</p>
    <a data-n="wiki" target="_blank" rel="noopener noreferrer">Open in Wiki</a></div>`;
  document.body.append(dialog);
  const q = n => dialog.querySelector('[data-n="' + n + '"]');
  let current = null, locations = [], selected = -1, best = -1, nearest = -1, generation = 0, placing = false, readiness = null;
  let metric = "", pageSize = 60;
  const setStatus = (message, bad = false) => { q('status').textContent = message; q('status').classList.toggle('wnav-error', bad); };
  const syncButtons = () => {
    const ready = !placing && readiness?.status === 'ready';
    q('place').disabled = !ready || selected < 0;
    q('place').textContent = selected >= 0 && selected === best ? 'Place best beacon' :
      selected >= 0 && selected === nearest ? 'Place closest beacon' : 'Place selected beacon';
    q('best').hidden = best < 0 || selected === best;
    q('best').disabled = !ready || best < 0;
    q('nearest').hidden = nearest < 0 || selected === nearest;
    q('nearest').disabled = !ready || nearest < 0;
    q('manual').disabled = !ready;
    const loc=locations[selected];
    q('selection').textContent = loc ? 'Selected: '+loc.label+' · '+loc.x+', '+loc.y+', '+loc.z : '';
  };
  async function request(url, body) {
    const response = await fetch(url, body === undefined ? {cache:'no-store'} :
      {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Request failed');
    return data;
  }
  function locationIndex(value) {
    return Number.isInteger(value) && value>=0 && value<locations.length ? value : -1;
  }
  function renderList() {
    const results=q('results');results.replaceChildren();
    const search=q('search').value.toLowerCase().trim().replace(/[,]/g,' ').split(/\s+/).filter(Boolean);
    const filtered=locations.map((loc,i)=>({loc,i})).filter(({loc})=>
      search.every(term=>(loc.label+' '+loc.x+' '+loc.y+' '+loc.z).toLowerCase().includes(term)));
    if(!locations.length) results.append(make('p','wnav-note','No coordinates returned by the public API. Open the Wiki or enter known coordinates manually.'));
    else if(!filtered.length)results.append(make('p','wnav-note','No locations match this search.'));
    for(const {loc,i} of filtered.slice(0,pageSize)){
      const label=make('label','wnav-location');
      const radio=make('input');radio.type='radio';radio.name='wnav-location';radio.checked=i===selected;
      radio.addEventListener('change',()=>{selected=i;syncButtons();});
      const info=make('div','wnav-info');
      const title=make('div','wnav-location-title');
      title.append(make('strong','',loc.label));
      if(i===best)title.append(make('span','wnav-tag wnav-tag-best','Best spot'));
      if(i===nearest)title.append(make('span','wnav-tag','Closest'));
      info.append(title,make('span','',loc.x+', '+loc.y+', '+loc.z+
         (loc.level!=null?' · gathering Lv. '+loc.level:'')+(loc.radius!=null?' · radius '+loc.radius:'')));
      if(Number.isInteger(loc.nearbyCount))info.append(make('span','wnav-density',loc.nearbyCount.toLocaleString()+' nearby '+metric));
      label.append(radio,info);
      if(loc.distance!=null)label.append(make('span','wnav-distance',loc.distance.toLocaleString()+' blocks'));
      results.append(label);
    }
    q('more').hidden=filtered.length<=pageSize;
    q('more').textContent='Show more ('+Math.max(0,filtered.length-pageSize).toLocaleString()+' remaining)';
    syncButtons();
  }
  function renderLocations(data) {
    locations=Array.isArray(data.locations)?data.locations:[];
    best=locationIndex(data.bestIndex);
    nearest=locationIndex(data.nearestIndex);
    // Unknown/ambiguous coordinates require an explicit selection.
    selected=best>=0?best:(!data.warning&&locations.length?0:-1);
    readiness=data.bridge;metric=data.densityMetric||'recorded locations';pageSize=60;
    q('warning').textContent=data.warning||'';q('warning').hidden=!data.warning;
    q('searchWrap').hidden=!locations.length;q('search').value='';
    q('ranking').textContent='Best spot = most distinct '+metric+' within '+data.densityRadius+
      ' horizontal blocks and '+data.verticalTolerance+' vertical blocks. Density estimates farming convenience, not drop rates or respawn speed.';
    q('ranking').hidden=!locations.length;
    renderList();
    setStatus((locations.length?locations.length.toLocaleString()+' locations found. ':'')+
      (readiness?.status==='ready'?'Ready to place beacon.':readiness?.message||'Bridge unavailable.'),readiness?.status!=='ready');
  }
  async function open(item) {
    const serial=++generation;current=item;placing=false;readiness=null;locations=[];selected=-1;best=-1;nearest=-1;
    q('title').textContent=item.name;
    q('wiki').href=wiki(item.name);
    q('results').replaceChildren();q('nearest').hidden=true;q('best').hidden=true;q('warning').hidden=true;q('ranking').hidden=true;q('searchWrap').hidden=true;q('more').hidden=true;
    for (const k of ['x','y','z']) q(k).value='';
    setStatus('Looking up gathering locations…');syncButtons();
    if(!dialog.open)dialog.showModal();
    try {
      const data=await request('/api/navigation/locations?key='+encodeURIComponent(item.key));
      if(serial!==generation)return;
      renderLocations(data);
    } catch(e) {
      if(serial!==generation)return;
      try {readiness=await request('/api/navigation/status');}catch{}
      if(serial!==generation)return;
      setStatus(e.message+' — use Wiki or manual coordinates.',true);syncButtons();
    }
  }
  async function place(location) {
    if(placing||!current||!location)return;
    const serial=generation;placing=true;syncButtons();setStatus('Sending beacon to Minecraft…');
    try{
      const reply=await request('/api/navigation/place',{key:current.key,x:location.x,y:location.y,z:location.z});
      const deadline=Date.now()+42000;
      // This is a short local acknowledgment check, not a Wynncraft API request.
      while(serial===generation&&Date.now()<deadline){
        await new Promise(resolve=>setTimeout(resolve,1000));
        if(serial!==generation)return;
        const status=await request('/api/navigation/status');readiness=status;
        if(status.requestId===reply.requestId&&status.result){
          if(status.result==='placed')setStatus(status.detail||'Beacon placed in Minecraft.');
          else setStatus(status.detail||'Beacon placement failed.',true);
          return;
        }
      }
      if(serial===generation)setStatus('No game acknowledgment yet. Check that Minecraft is running and retry.',true);
    }catch(e){if(serial===generation)setStatus(e.message,true);}
    finally{if(serial===generation){placing=false;syncButtons();}}
  }
  q('close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>{++generation;placing=false;});
  q('place').addEventListener('click',()=>place(locations[selected]));
  q('best').addEventListener('click',()=>place(locations[best]));
  q('nearest').addEventListener('click',()=>place(locations[nearest]));
  q('search').addEventListener('input',()=>{pageSize=60;renderList();});
  q('more').addEventListener('click',()=>{pageSize+=60;renderList();});
  q('manual').addEventListener('click',()=>{
    const p={};
    for(const k of ['x','y','z']){
      const v=q(k).value.trim();
      if(!v||!Number.isInteger(Number(v)))return setStatus('Enter all three whole-number coordinates.',true);
      p[k]=Number(v);
    }
    place(p);
  });
  // Read-only market contract integration uses the existing validated location dialog.
  if(typeof window!=='undefined') window.wynnOpenGatheringLocation = open;
  function decorate(){
    const list=document.getElementById('stageList');
    const stages=getState()?.stages;
    if(!list||!Array.isArray(stages))return;
    for(const panel of list.querySelectorAll('.wce-details:not([hidden])')){
      const stage=stages.find(s=>'wce-details-'+s.id===panel.id);
      if(!stage)continue;
      const items=[...(stage.materials||[]),...(stage.ingredients||[])];
      for(const line of panel.querySelectorAll('.wce-line')){
        if(line.querySelector('.wnav-actions'))continue;
        const item=items.find(i=>i.name===line.firstElementChild?.textContent);
        if(!item)continue;
        line.classList.add('wnav-line');
        const actions=make('div','wnav-actions');
        const link=make('a','wnav-link','Open in Wiki');link.href=wiki(item.name);link.target='_blank';link.rel='noopener noreferrer';
        const beacon=make('button','wnav-beacon','Place Beacon');beacon.type='button';
        beacon.addEventListener('click',()=>open(item));
        actions.append(link,beacon);line.append(actions);
      }
    }
  }
  const list=document.getElementById('stageList');
  if(list){new MutationObserver(decorate).observe(list,{childList:true,subtree:true});decorate();}
})();
