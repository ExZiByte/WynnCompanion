/* Character completion: read-only, independent of the crafting selection. */
(() => {
  'use strict';
  const init = () => {
    if (typeof setView !== 'function' || document.getElementById('completion')) return;
    const main = document.querySelector('main'), nav = document.querySelector('.sidebar nav');
    if (!main || !nav) return;
    const html = value => String(value ?? '').replace(/[&<>"']/g, x => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
    const fmt = value => Number.isSafeInteger(value) && value >= 0 ? value.toLocaleString() : '—';
    const total = block => block?.total ?? null;
    const time = ms => {
      if (!Number.isSafeInteger(ms) || ms < 0) return '—';
      const sec = Math.floor(ms / 1000);
      return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2,'0') + '.' + String(ms % 1000).padStart(3,'0');
    };
    const label = c => {
      const cls = String(c.reskin || c.type || 'Unknown').toLowerCase().replace(/^./,x=>x.toUpperCase());
      return (c.nickname ? c.nickname + ' · ' : '') + cls + (c.combatLevel == null ? '' : ' · Lv. ' + c.combatLevel);
    };
    const navButton = document.createElement('button');
    navButton.className = 'nav'; navButton.dataset.view = 'completion';
    navButton.title = 'Character completion'; navButton.setAttribute('aria-label','Character completion');
    navButton.innerHTML = '<span class="nav-icon" aria-hidden="true">✓</span> Character completion';
    nav.append(navButton);
    const page = document.createElement('section');
    page.id = 'completion'; page.className = 'view wct'; page.hidden = true;
    page.innerHTML = `
      <div class="page-heading"><div><h1>Character completion</h1><p data-wct="identity">Character progression · Wynncraft API</p></div><div class="wct-select"><label for="wct-character">Viewing character</label><select id="wct-character" data-wct="character"></select></div></div>
      <div class="notice estimate" data-wct="status" role="status">Waiting for the first profile sync…</div>
      <div data-wct="content" hidden>
        <div class="stat-grid wct-stats" data-wct="stats"></div>
        <section class="list-panel">
          <div class="section-heading wct-quest-head"><div><h2>Completed quests</h2><p data-wct="quest-note"></p></div><input type="search" class="textfield" data-wct="search" placeholder="Search completed quests" aria-label="Search completed quests"></div>
          <div data-wct="quest-progress"></div><div class="wct-quests" data-wct="quests"></div>
        </section>
        <div class="wct-details">
          <section class="list-panel"><div class="section-heading"><div><h2>Dungeons</h2><p>Recorded clears by dungeon</p></div></div><div data-wct="dungeons"></div></section>
          <section class="list-panel"><div class="section-heading"><div><h2>Raids</h2><p>Recorded clears by raid</p></div></div><div data-wct="raids"></div></section>
          <section class="list-panel wct-trials"><div class="section-heading"><div><h2>Time trials</h2><p>Completed trials, medals and best times</p></div></div><div data-wct="timeTrials"></div></section>
        </div>
        <section class="list-panel"><div class="section-heading"><div><h2>All characters</h2><p>Compare completion across this account</p></div></div><div class="wct-overflow" data-wct="comparison"></div></section>
      </div>`;
    main.append(page);
    const q = name => page.querySelector('[data-wct="' + name + '"]');
    let report = null, selected = '', account = '', seen = '', fetching = false, sequence = 0;
    let retryAt = 0, seenState = null, seenAt = Date.now();
    const empty = message => '<div class="empty-state">' + html(message) + '</div>';
    const marker = () => typeof state !== 'undefined' ? state?.completionTracker : null;
    const signature = s => s ? JSON.stringify([s.version,s.generation,s.player,s.status,s.available,s.checked,s.error]) : '';
    const showStatus = (message, warn=false) => {
      const el = q('status');
      el.textContent = message; el.classList.toggle('estimate',!warn);
    };
    function drawQuests(c) {
      const list = c?.quests;
      const query = q('search').value.toLocaleLowerCase().trim();
      if (!Array.isArray(list)) {
        q('quests').innerHTML = empty('Quest completion data is unavailable.');
        return;
      }
      const matches = list.filter(name => name.toLocaleLowerCase().includes(query));
      q('quests').innerHTML = matches.length ? '<ul>' + matches.map(name => '<li><span aria-hidden="true">✓</span>'+html(name)+'</li>').join('')+'</ul>' :
        empty(query ? 'No completed quests match your search.' : 'No completed quests recorded.');
    }
    function drawBlock(key, block) {
      const records = block?.list;
      if (!Array.isArray(records)) { q(key).innerHTML = empty('Detailed records unavailable.'); return; }
      if (!records.length) { q(key).innerHTML = empty('No completions recorded.'); return; }
      const trials = key === 'timeTrials';
      const head = '<thead><tr><th scope="col">'+(trials?'Trial':'Name')+'</th><th scope="col">'+(trials?'Medals':'Clears')+'</th>'+(trials?'<th scope="col">Best time</th>':'')+'</tr></thead>';
      const sorted = trials ? records : [...records].sort((a,b)=>b.count-a.count || a.name.localeCompare(b.name));
      q(key).innerHTML = '<div class="wct-overflow"><table>'+head+'<tbody>'+sorted.map(r => '<tr><td>'+html(r.name)+'</td><td>'+fmt(trials?r.medals:r.count)+'</td>'+(trials?'<td>'+time(r.bestTime)+'</td>':'')+'</tr>').join('')+'</tbody></table></div>';
    }
    const quests = c => Array.isArray(c.quests) ? c.quests.length : null;
    function draw() {
      const chars = report?.characters || [];
      const options = q('character');
      const acct = (report?.player || '') + ':' + (report?.generation ?? '');
      if (account !== acct) { account = acct; selected = ''; q('search').value = ''; }
      if (!chars.some(c=>c.uuid===selected)){
        selected = [report?.selectedCharacter,report?.activeCharacter,chars[0]?.uuid].find(id => chars.some(c=>c.uuid===id)) || '';
      }
      q('identity').textContent = report?.username ? report.username+' · Character progression' : 'Character progression · Wynncraft API';
      const optHtml = chars.map(c => '<option value="'+html(c.uuid)+'">'+html(label(c))+(c.uuid===report.activeCharacter?' · Active':'')+'</option>').join('');
      const newOptions = optHtml || '<option value="">No characters available</option>';
      // Avoid disrupting an open selector on ordinary completion updates.
      if (options.dataset.options !== newOptions) { options.innerHTML = newOptions; options.dataset.options = newOptions; }
      options.disabled = !chars.length;
      options.value = selected;
      const c = chars.find(c=>c.uuid===selected);
      const status = report?.status;
      const stamp = report?.checked ? new Date(report.checked).toLocaleTimeString() : '';
      if (status==='disconnected') showStatus('Connect your Wynncraft player in Settings or the profile header.');
      else if (status==='error') showStatus(report.error || 'Wynncraft API unavailable. Waiting for a successful sync.',true);
      else if (status==='paused') showStatus(stamp ? 'API sync paused · Last successful read '+stamp : 'API sync paused. Enable it to retrieve completion data.',true);
      else if (!c) showStatus('Waiting for the next successful Wynncraft profile sync…');
      else if (c.restricted) showStatus('This character’s data is restricted by Wynncraft profile access rules.',true);
      else showStatus('Last successful API read '+stamp+' · Updates with your existing sync interval.');
      q('content').hidden = !c;
      if (!c) return;
      const cards = [
        ['Content completion',c.contentCompletion,'Wynncraft-reported score'],
        ['Quests completed',quests(c),'Named quest completions'],
        ['Discoveries',c.discoveries,'API total'],
        ['Caves',c.caves,'API total'],
        ['Dungeon clears',total(c.dungeons),'Includes repeat clears'],
        ['Raid clears',total(c.raids),'Includes repeat clears'],
        ['World events',c.worldEvents,'API total'],
        ['Lootruns',c.lootruns,'API total'],
        ['Time trials',total(c.timeTrials),'Completed trials']
      ];
      q('stats').innerHTML = cards.map(([title,value,sub])=>'<div class="stat"><div class="label">'+title+'</div><strong class="'+(value==null?'':'accent')+'">'+fmt(value)+'</strong><div class="sub">'+(value==null?'Unavailable':sub)+'</div></div>').join('');
      const n = quests(c), max = report.questTotal, progress = q('quest-progress');
      q('quest-note').textContent = n == null ? 'Quest records unavailable' : fmt(n)+' completed · searchable by name';
      // Quest count is a global reference, not proof of a per-character quest cap.
      if (n != null && Number.isSafeInteger(max) && max > 0) {
        const pct = Math.min(100,Math.round(n/max*100));
        progress.innerHTML = '<div class="wct-quest-progress"><div><strong>'+fmt(n)+' / '+fmt(max)+'</strong><span>World quest count'+(report.questTotalStale?' (last known)':'')+'</span></div>'+
          (n<=max?'<div class="progress-track" role="progressbar" aria-label="Completed quest names compared with world quest count" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+pct+'"><span style="width:'+pct+'%"></span></div>':'')+
          '<small>Global reference only; the API does not identify unfinished quests or character-specific eligibility.</small></div>';
      } else progress.innerHTML = '';
      drawQuests(c);
      for (const key of ['dungeons','raids','timeTrials']) drawBlock(key,c[key]);
      q('comparison').innerHTML = '<table><thead><tr><th scope="col">Character</th><th scope="col">Content score</th><th scope="col">Quests</th><th scope="col">Discoveries</th><th scope="col">Caves</th><th scope="col">Dungeon clears</th><th scope="col">Raid clears</th><th scope="col">Trials</th></tr></thead><tbody>'+
        chars.map(ch=>'<tr class="'+(ch.uuid===selected?'wct-chosen':'')+'"><td><button type="button" class="wct-character-link" data-wct-select="'+html(ch.uuid)+'">'+html(label(ch))+'</button></td>'+[ch.contentCompletion,quests(ch),ch.discoveries,ch.caves,total(ch.dungeons),total(ch.raids),total(ch.timeTrials)].map(x=>'<td>'+fmt(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
    }
    async function load(force=false) {
      if (page.hidden || fetching || (!force && Date.now() < retryAt)) return;
      const m = marker(), key = signature(m);
      if (!force && key===seen) return;
      fetching = true;
      const id = ++sequence;
      try {
        const response = await fetch('/api/completion', {cache:'no-store'});
        if (!response.ok) throw Error('Completion endpoint unavailable');
        const data = await response.json();
        if (id !== sequence || page.hidden) return;
        // A profile change while the request was in flight must not show old characters.
        const current = marker();
        if (current && current.generation !== data.generation) return;
        report = data;
        seen = signature(data);
        draw();
      } catch (_) {
        showStatus('Local completion tracker unavailable. Retrying…',true);
        seen = ''; retryAt = Date.now()+3000;
      } finally { fetching = false; }
    }
    function select(id) {
      if (!report?.characters.some(c=>c.uuid===id)) return;
      selected = id; q('search').value = ''; draw();
    }
    q('character').addEventListener('change', e=>select(e.target.value));
    q('search').addEventListener('input', ()=>drawQuests(report?.characters.find(c=>c.uuid===selected)));
    page.addEventListener('click', e=>{
      const b = e.target.closest('[data-wct-select]');
      if (b) { select(b.dataset.wctSelect); window.scrollTo({top:0,behavior:'smooth'}); }
    });
    // Initialize after all prior add-ons install their setView wrappers.
    const originalSetView = setView;
    setView = function(v) {
      if (v !== 'completion') return originalSetView(v);
      view = 'completion'; document.body.classList.remove('wac-open');
      document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!=='completion');
      document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.view===v));
      document.getElementById('breadcrumb').textContent = 'Character completion';
      window.scrollTo({top:0});
      load(true);
    };
    setInterval(()=>{
      if (page.hidden) return;
      // Existing state poll drives detail reads; no Wynncraft calls from browser.
      const s = typeof state !== 'undefined' ? state : null;
      if (s !== seenState) { seenState=s; seenAt=Date.now(); }
      if (Date.now()-seenAt>8000) {
        showStatus('Local dashboard connection unavailable; displayed data may be outdated.',true);
        seen = '';
        return;
      }
      const m = marker();
      if (m && report && (m.generation !== report.generation || !m.available)) {
        if (report.available) { report = {...m,characters:[]}; draw(); }
      }
      load();
    },700);
  };
  if (document.readyState!=='complete') document.addEventListener('DOMContentLoaded',init,{once:true});
  else init();
})();
