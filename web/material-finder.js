/* Explore crafting material outputs and quality tiers, independent of the plan. */
(()=>{
  'use strict';
  function init(){
    const main=document.querySelector('main'),nav=document.querySelector('.sidebar nav');
    if(!main||!nav||document.getElementById('material-finder'))return;
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const num=v=>Number.isSafeInteger(v)?v.toLocaleString():'—';
    const label=s=>String(s||'').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
    const btn=document.createElement('button');btn.className='nav';btn.dataset.view='material-finder';btn.title='Material finder';btn.innerHTML='<span class="nav-icon">▧</span> Material finder';nav.append(btn);
    const page=document.createElement('section');page.id='material-finder';page.className='view wif';page.hidden=true;
    page.innerHTML=`
      <div class="page-heading"><div><h1>Material finder</h1><p>Find crafting materials from mining, woodcutting, farming and fishing.</p></div></div>
      <div class="stat-grid wif-stats"><div class="stat"><div class="label">Materials</div><strong data-wmf="total">—</strong><div class="sub">Distinct material outputs</div></div><div class="stat"><div class="label">With recorded nodes</div><strong data-wmf="located">—</strong><div class="sub">Official gathering map</div></div><div class="stat"><div class="label">Matching materials</div><strong data-wmf="matches">—</strong><div class="sub">Current filters</div></div></div>
      <div class="notice estimate" data-wmf="status" role="status">Loading the material catalog and gathering map…</div>
      <section class="list-panel">
        <div class="wif-toolbar"><label class="wif-search">Search<input class="textfield" data-wmf="search" type="search" placeholder="Oak, ingot, fishing…" autocomplete="off" aria-label="Search materials"></label>
        <label>Gathering profession<select data-wmf="profession"><option value="all">All gathering</option><option value="mining">Mining</option><option value="woodcutting">Woodcutting</option><option value="farming">Farming</option><option value="fishing">Fishing</option><option value="unknown">Unknown</option></select></label>
        <label>Used in crafting<select data-wmf="used"><option value="all">All crafting</option><option value="alchemism">Alchemism</option><option value="armouring">Armouring</option><option value="cooking">Cooking</option><option value="jeweling">Jeweling</option><option value="scribing">Scribing</option><option value="tailoring">Tailoring</option><option value="weaponsmithing">Weaponsmithing</option><option value="woodworking">Woodworking</option></select></label>
        <label>Material type<select data-wmf="kind"><option value="all">All types</option><option value="ingot">Ingots</option><option value="gem">Gems</option><option value="plank">Wood / planks</option><option value="paper">Paper</option><option value="string">String</option><option value="grains">Grains</option><option value="oil">Oil</option><option value="meat">Meat</option><option value="unknown">Unknown</option></select></label>
        <label>Sort<select data-wmf="sort"><option value="name">Name A–Z</option><option value="level">Level low to high</option><option value="level-desc">Level high to low</option><option value="sources">Most recorded nodes</option></select></label></div>
        <div class="wif-toolbar wif-level"><label>Min. level<input class="textfield" type="number" min="1" max="200" placeholder="Any" data-wmf="minLevel"></label><label>Max. level<input class="textfield" type="number" min="1" max="200" placeholder="Any" data-wmf="maxLevel"></label><label>Quality tier<select data-wmf="tier"><option value="all">All tiers</option><option value="1">Tier 1</option><option value="2">Tier 2</option><option value="3">Tier 3</option></select></label><label>Locations<select data-wmf="locations"><option value="all">All materials</option><option value="known">Nodes recorded</option><option value="unknown">No data / nodes</option></select></label><button class="button secondary small" data-wmf="clear">Clear filters</button><span>Quality tiers share the same nodes. Best spot uses recorded node density, not drop rates.</span></div>
        <div data-wmf="list"></div>
        <div class="wif-pagination"><button class="button secondary small" data-wmf="prev" disabled>Previous</button><span data-wmf="page">—</span><button class="button secondary small" data-wmf="next" disabled>Next</button></div>
      </section>`;
    main.append(page);
    const q=k=>page.querySelector('[data-wmf="'+k+'"]');
    let report=null,reading=false,lastPoll=0,pageNum=1,version=null;
    const select=k=>q(k).value||'all';
    function draw(){
      const data=report?.data||[],term=q('search').value.trim().toLowerCase(),profession=select('profession'),used=select('used'),kind=select('kind'),tier=select('tier'),located=select('locations'),sort=q('sort').value||'name';
      const minText=q('minLevel').value,maxText=q('maxLevel').value,min=minText===''?null:Number(minText),max=maxText===''?null:Number(maxText);
      const rows=data.filter(r=>(!term||[r.name,r.resource,r.profession,r.materialType,...r.aliases,...r.usedBy].join(' ').toLowerCase().includes(term))&&
        (profession==='all'||(r.profession||'unknown')===profession)&&(used==='all'||r.usedBy.includes(used))&&(kind==='all'||(r.materialType||'unknown')===kind)&&
        (tier==='all'||r.tiers.includes(Number(tier)))&&(located==='all'||located==='known'&&r.sourceCount>0||located==='unknown'&&!(r.sourceCount>0))&&
        (min===null||r.level!=null&&r.level>=min)&&(max===null||r.level!=null&&r.level<=max));
      const cmp=(a,b)=>a.name.localeCompare(b.name);
      rows.sort((a,b)=>sort==='level'?(a.level??Infinity)-(b.level??Infinity)||cmp(a,b):sort==='level-desc'?(b.level??-1)-(a.level??-1)||cmp(a,b):sort==='sources'?(b.sourceCount??-1)-(a.sourceCount??-1)||cmp(a,b):cmp(a,b));
      const size=50,pages=Math.max(1,Math.ceil(rows.length/size));pageNum=Math.max(1,Math.min(pageNum,pages));
      q('total').textContent=report?.loaded?num(data.length):'—';q('located').textContent=report?.nodesLoaded?num(data.filter(r=>r.sourceCount>0).length):'—';q('matches').textContent=report?.loaded?num(rows.length):'—';
      q('page').textContent=report?.loaded?'Page '+pageNum+' / '+pages+' · '+num(rows.length)+' materials':'—';q('prev').disabled=pageNum<=1;q('next').disabled=pageNum>=pages;
      q('list').innerHTML=!report?.loaded?'<div class="empty-state">Waiting for the material catalog.</div>':rows.length?
        '<div class="wif-heading"><span>Material / profession</span><span>Quality / level</span><span>Gathering nodes</span><span>Actions</span></div>'+rows.slice((pageNum-1)*size,pageNum*size).map(r=>`<article class="wif-row"><div><strong>${esc(r.name)}</strong><small>${esc(label(r.profession)||'Gathering profession unknown')}${r.aliases.length?' · '+esc(r.aliases.join(', ')):''}</small><small>${r.usedBy.length?'Used in '+esc(r.usedBy.map(label).join(', ')):'Crafting uses not provided'}</small></div><div><span class="wif-tier">${r.tiers.length?'Tier '+(r.tiers.length===3?'1–3':r.tiers.join(', ')):'Unknown tier'}</span><small>Gathering Lv. ${num(r.level)}</small></div><div><strong>${num(r.sourceCount)}</strong><small>${r.warning?'Candidate nodes · verify profession':r.sourceCount==null?'Map unavailable / loading':r.sourceCount>0?'Recorded gathering nodes':'No recorded nodes'}</small></div><div class="button-row"><button class="button primary small" data-wmf-open="${esc(r.key)}">Find locations</button><a class="button secondary small" href="https://wynncraft.wiki.gg/wiki/${encodeURIComponent(r.wiki.replaceAll(' ','_'))}" target="_blank" rel="noopener noreferrer">Wiki</a></div></article>`).join(''):'<div class="empty-state">No materials match your filters.</div>';
    }
    async function load(){
      if(page.hidden||reading)return;reading=true;lastPoll=Date.now();
      try{
        const response=await fetch('/api/materials',{cache:'no-store'});if(!response.ok)throw Error('Local material catalog unavailable.');
        const fresh=await response.json(),changed=fresh.version!==version||!report;report=fresh;version=fresh.version;
        const map=fresh.nodeError?(fresh.nodesLoaded?'Showing cached gathering nodes. ':'Gathering map unavailable. '):fresh.nodesLoaded?'Map refreshed '+new Date(fresh.nodesChecked).toLocaleString()+'. ':fresh.busy?'Loading gathering map… ':'Waiting for gathering map. ';
        q('status').textContent=map+(fresh.itemError?'Showing known reference materials and any last-known item data.':fresh.itemsChecked?'Official item catalog + gathering reference.':'Gathering reference available while item catalog loads.');
        if(changed)draw();
      }catch(e){q('status').textContent=e.message+' Existing results may be stale.';}finally{reading=false;}
    }
    for(const k of ['search','profession','used','kind','tier','locations','sort','minLevel','maxLevel'])q(k).addEventListener(k==='search'||k.endsWith('Level')?'input':'change',()=>{pageNum=1;draw();});
    q('clear').addEventListener('click',()=>{for(const k of ['search','minLevel','maxLevel'])q(k).value='';for(const k of ['profession','used','kind','tier','locations'])q(k).value='all';q('sort').value='name';pageNum=1;draw();});
    q('prev').addEventListener('click',()=>{pageNum--;draw();});q('next').addEventListener('click',()=>{pageNum++;draw();});
    page.addEventListener('click',e=>{
      const b=e.target.closest('[data-wmf-open]');if(!b)return;
      const row=report?.data?.find(r=>r.key===b.dataset.wmfOpen);if(!row)return;
      if(typeof window.wynnOpenGatheringLocation==='function')window.wynnOpenGatheringLocation({key:row.key,name:row.name});
      else toast('Navigation dialog unavailable. Restart the local dashboard.',true);
    });
    const previous=setView;
    setView=function(v){
      if(v!=='material-finder')return previous(v);
      view=v;document.body.classList.remove('wac-open');document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!==v);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));document.getElementById('breadcrumb').textContent='Material finder';window.scrollTo({top:0});load();
    };
    setInterval(()=>{if(!page.hidden&&Date.now()-lastPoll>(report?.busy?1500:15000))load();},1000);
  }
  if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
