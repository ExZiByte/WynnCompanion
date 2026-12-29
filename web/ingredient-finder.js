/* Search the full official ingredient catalog; reuse validated navigation. */
(()=>{
  'use strict';
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav');
    if(!main||!nav||document.getElementById('ingredient-finder'))return;
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const num=v=>Number.isSafeInteger(v)?v.toLocaleString():'—';
    const btn=document.createElement('button');btn.className='nav';btn.dataset.view='ingredient-finder';btn.title='Ingredient finder';btn.innerHTML='<span class="nav-icon">⌕</span> Ingredient finder';nav.append(btn);
    const page=document.createElement('section');page.id='ingredient-finder';page.className='view wif';page.hidden=true;
    page.innerHTML=`
      <div class="page-heading"><div><h1>Ingredient finder</h1><p>Find any crafting ingredient, including ingredients outside your leveling plan.</p></div></div>
      <div class="stat-grid wif-stats"><div class="stat"><div class="label">Ingredients</div><strong data-wif="total">—</strong><div class="sub">Official item database</div></div><div class="stat"><div class="label">With recorded coordinates</div><strong data-wif="located">—</strong><div class="sub">Known mob-drop locations</div></div><div class="stat"><div class="label">Matching ingredients</div><strong data-wif="matches">—</strong><div class="sub">Current filters</div></div></div>
      <div class="notice estimate" data-wif="status" role="status">Loading the official ingredient catalog…</div>
      <section class="list-panel">
        <div class="wif-toolbar"><label class="wif-search">Search<input class="textfield" data-wif="search" type="search" placeholder="Search any ingredient or profession…" autocomplete="off" aria-label="Search ingredients"></label>
        <label>Tier<select data-wif="tier"><option value="all">All tiers</option><option value="0">0 stars</option><option value="1">1 star</option><option value="2">2 stars</option><option value="3">3 stars</option><option value="unknown">Unknown</option></select></label>
        <label>Profession<select data-wif="profession"><option value="all">All professions</option></select></label>
        <label>Locations<select data-wif="locations"><option value="all">All ingredients</option><option value="known">Coordinates available</option><option value="unknown">No recorded coordinates</option></select></label>
        <label>Sort<select data-wif="sort"><option value="name">Name A–Z</option><option value="level">Level low to high</option><option value="level-desc">Level high to low</option><option value="sources">Most recorded locations</option></select></label></div>
        <div class="wif-toolbar wif-level"><label>Min. level<input class="textfield" type="number" min="0" max="200" placeholder="Any" data-wif="minLevel"></label><label>Max. level<input class="textfield" type="number" min="0" max="200" placeholder="Any" data-wif="maxLevel"></label><button class="button secondary small" data-wif="clear">Clear filters</button><span>Best spot uses recorded-location density, not drop rates. Ingredients without coordinates remain searchable.</span></div>
        <div data-wif="list"></div>
        <div class="wif-pagination"><button class="button secondary small" data-wif="prev" disabled>Previous</button><span data-wif="page">—</span><button class="button secondary small" data-wif="next" disabled>Next</button></div>
      </section>`;
    main.append(page);
    const q=k=>page.querySelector('[data-wif="'+k+'"]');
    let report=null,reading=false,lastPoll=0,pageNum=1,version=-1,filtersReady=false;
    function label(s){return String(s).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());}
    function draw(){
      const data=report?.data||[];
      const term=q('search').value.trim().toLowerCase(),tier=q('tier').value,profession=q('profession').value,located=q('locations').value,sort=q('sort').value;
      const minText=q('minLevel').value,maxText=q('maxLevel').value,min=minText===''?null:Number(minText),max=maxText===''?null:Number(maxText);
      let rows=data.filter(r=>(!term||(r.name+' '+r.internalName+' '+r.professions.join(' ')).toLowerCase().includes(term))&&(tier==='all'||tier==='unknown'&&r.tier==null||String(r.tier)===tier)&&(profession==='all'||r.professions.includes(profession))&&(located==='all'||located==='known'&&r.sourceCount>0||located==='unknown'&&r.sourceCount===0)&&(min===null||r.level!=null&&r.level>=min)&&(max===null||r.level!=null&&r.level<=max));
      const cmp=(a,b)=>a.name.localeCompare(b.name);
      rows.sort((a,b)=>sort==='level'?(a.level??Infinity)-(b.level??Infinity)||cmp(a,b):sort==='level-desc'?(b.level??-1)-(a.level??-1)||cmp(a,b):sort==='sources'?b.sourceCount-a.sourceCount||cmp(a,b):cmp(a,b));
      const pageSize=50,pages=Math.max(1,Math.ceil(rows.length/pageSize));pageNum=Math.max(1,Math.min(pages,pageNum));
      q('total').textContent=report?.loaded?num(data.length):'—';q('located').textContent=report?.loaded?num(data.filter(r=>r.sourceCount>0).length):'—';q('matches').textContent=report?.loaded?num(rows.length):'—';
      q('page').textContent=report?.loaded?'Page '+pageNum+' / '+pages+' · '+num(rows.length)+' ingredients':'—';q('prev').disabled=pageNum<=1;q('next').disabled=pageNum>=pages;
      q('list').innerHTML=!report?.loaded?'<div class="empty-state">Ingredient catalog not yet available. The local server will retry if Wynncraft is unavailable.</div>':rows.length?
        '<div class="wif-heading"><span>Ingredient</span><span>Tier / level</span><span>Recorded locations</span><span>Actions</span></div>'+rows.slice((pageNum-1)*pageSize,pageNum*pageSize).map(r=>`<article class="wif-row"><div><strong>${esc(r.name)}</strong><small>${r.professions.length?esc(r.professions.map(label).join(', ')):'Profession not provided'}</small></div><div><span class="wif-tier">${r.tier==null?'Unknown tier':r.tier===0?'0 stars':'★'.repeat(r.tier)}</span><small>Lv. ${num(r.level)}</small></div><div><strong>${r.sourceCount>0?num(r.sourceCount):'—'}</strong><small>${r.sourceCount>0?'Recorded drop points':'No points in catalog'}</small></div><div class="button-row"><button class="button primary small" data-wif-open="${esc(r.key)}">Find locations</button><a class="button secondary small" href="https://wynncraft.wiki.gg/wiki/Special:Search?search=${encodeURIComponent(r.name)}" target="_blank" rel="noopener noreferrer">Wiki</a></div></article>`).join(''):'<div class="empty-state">No ingredients match your filters.</div>';
    }
    async function load(){
      if(page.hidden||reading)return;reading=true;lastPoll=Date.now();
      try{
        const response=await fetch('/api/ingredients',{cache:'no-store'});if(!response.ok)throw Error('Local ingredient catalog unavailable.');
        const fresh=await response.json();
        const changed=fresh.version!==version||Boolean(report?.loaded)!==fresh.loaded||!filtersReady;
        report=fresh;version=fresh.version;
        q('status').textContent=fresh.error?(fresh.loaded?'Showing last known ingredient catalog · ':'')+fresh.error:fresh.busy?'Fetching Wynncraft item database…':fresh.loaded?'Catalog refreshed '+new Date(fresh.checked).toLocaleString()+' · Cached for one hour.':'Waiting for the ingredient catalog…';
        if(changed){
          const current=q('profession').value||'all';
          const prof=[...new Set((fresh.data||[]).flatMap(r=>r.professions))].sort();
          q('profession').innerHTML='<option value="all">All professions</option>'+prof.map(p=>'<option value="'+esc(p)+'">'+esc(label(p))+'</option>').join('');
          q('profession').value=prof.includes(current)?current:'all';
          filtersReady=true;draw();
        }
      }catch(e){q('status').textContent=e.message+' · Existing results may be stale.';}finally{reading=false;}
    }
    for(const k of ['search','tier','profession','locations','sort','minLevel','maxLevel'])q(k).addEventListener(k==='search'||k.endsWith('Level')?'input':'change',()=>{pageNum=1;draw();});
    q('clear').addEventListener('click',()=>{for(const k of ['search','minLevel','maxLevel'])q(k).value='';for(const k of ['tier','profession','locations'])q(k).value='all';q('sort').value='name';pageNum=1;draw();});
    q('prev').addEventListener('click',()=>{pageNum--;draw();});q('next').addEventListener('click',()=>{pageNum++;draw();});
    page.addEventListener('click',e=>{
      const b=e.target.closest('[data-wif-open]');if(!b)return;
      const row=report?.data?.find(r=>r.key===b.dataset.wifOpen);if(!row)return;
      if(typeof window.wynnOpenGatheringLocation==='function')window.wynnOpenGatheringLocation({key:row.key,name:row.name});
      else toast('Navigation dialog unavailable. Restart the local dashboard.',true);
    });
    const previous=setView;
    setView=function(v){
      if(v!=='ingredient-finder')return previous(v);
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));document.getElementById('breadcrumb').textContent='Ingredient finder';window.scrollTo({top:0});load();
    };
    setInterval(()=>{if(!page.hidden&&Date.now()-lastPoll>(report?.busy?1500:15000))load();},1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
