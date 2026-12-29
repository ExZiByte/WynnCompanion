/* Add-on UI for Wynn Companion; intentionally leaves the existing app intact. */
(() => {
  'use strict';
  const names = [
    ['alchemism', 'Alchemism'], ['armouring', 'Armouring'],
    ['cooking', 'Cooking'], ['jeweling', 'Jeweling'], ['scribing', 'Scribing'],
    ['tailoring', 'Tailoring'], ['weaponsmithing', 'Weaponsmithing'],
    ['woodworking', 'Woodworking']
  ];
  const settings = document.createElement('section');
  settings.className = 'list-panel settings-card psync-settings';
  settings.innerHTML = `
    <div class="psync-heading"><div><h2>Wynncraft profession sync</h2>
      <p>Read public character levels and XP from Wynncraft.</p></div>
      <span class="psync-pill" data-ps="badge">Not connected</span></div>
    <label for="ps-player">Minecraft username or player UUID</label>
    <div class="psync-row"><input class="textfield" id="ps-player" autocomplete="off" placeholder="Username or UUID" spellcheck="false">
      <button type="button" class="button primary" data-ps="connect">Find characters</button></div>
    <label for="ps-character">Character for this dashboard</label>
    <div class="psync-row"><select id="ps-character" disabled><option value="">Connect a player first</option></select>
      <button type="button" class="button secondary" data-ps="select" disabled>Use character</button></div>
    <div class="psync-options">
      <label class="psync-check"><input type="checkbox" id="ps-enabled" checked> Automatically sync profession levels</label>
      <label class="psync-check"><input type="checkbox" id="ps-retire" checked> Retire completed crafting level brackets</label>
      <label class="psync-interval" for="ps-interval">API refresh interval <input id="ps-interval" type="number" min="10" max="3600" step="1" value="20"> seconds</label>
    </div>
    <div class="button-row"><button type="button" class="button primary" data-ps="save">Save settings</button>
      <button type="button" class="button secondary" data-ps="sync">Sync now</button></div>
    <div class="psync-status" data-ps="status" role="status" aria-live="polite"></div>
    <div class="psync-message" data-ps="message" role="status" hidden></div>
    <p class="psync-note">Wynncraft may cache results for about two minutes, even with faster polling. Auto-retirement applies only to supported original plans. Levels within an unfinished bracket are shown as progress but do not invent craft counts. Use a separate dashboard state for each character.</p>`;
  const crafting = document.createElement('section');
  crafting.className = 'list-panel psync-crafting';
  crafting.innerHTML = `
    <div class="psync-heading"><div><h2>Live profession levels</h2><p data-ps="character">Connect and choose a character in Settings.</p></div>
      <span class="psync-pill" data-ps="badge">Not connected</span></div>
    <div class="psync-grid" data-ps="grid"></div>
    <div class="psync-foot"><span data-ps="retired">No automatically completed brackets</span><span data-ps="checked"></span></div>
    <p class="psync-note" data-ps="warning" hidden></p>`;
  const grid = document.querySelector('#settings .settings-grid') || document.querySelector('#settings');
  const cards = document.querySelector('#professionCards');
  const craftView = document.querySelector('#crafting');
  if (grid) grid.prepend(settings);
  else (document.querySelector('main') || document.body).append(settings);
  if (cards) cards.before(crafting);
  else if (craftView) craftView.append(crafting);
  else settings.after(crafting);
  const q = (name, parent = settings) => parent.querySelector('[data-ps="' + name + '"]');
  const player = settings.querySelector('#ps-player'), character = settings.querySelector('#ps-character');
  const enabled = settings.querySelector('#ps-enabled'), retire = settings.querySelector('#ps-retire');
  const interval = settings.querySelector('#ps-interval');
  let latest = null, initialized = false, changing = false, polling = false, choiceSignature = '';
  let message = '', messageBad = false, actionSerial = 0;
  const formatTime = n => n ? new Date(n).toLocaleTimeString() : 'Never';
  const describe = (c, active) => {
    const label = c.nickname || c.reskin || c.type || 'Character';
    return label + (c.combatLevel ? ' · Lv. ' + c.combatLevel : '') +
      ' · ' + c.uuid.slice(0, 8) + (active === c.uuid ? ' · Last active' : '') +
      (!c.hasProfessions ? ' · No public professions' : '');
  };
  function flash(text, bad = false) {
    message = text; messageBad = bad;
    const node = q('message');
    node.textContent = message; node.hidden = !message;
    node.classList.toggle('psync-error', bad);
  }
  function statusLabel(s) {
    if (s.status === 'working') return 'Syncing…';
    if (s.error) return 'API unavailable';
    if (!s.player) return 'Not connected';
    if (!s.enabled) return 'Paused';
    if (s.lastSuccess) return s.selectedCharacter ? 'Synced' : 'Choose character';
    return 'Waiting for API';
  }
  function render(s) {
    latest = s;
    if (!initialized) {
      player.value = s.player || ''; enabled.checked = s.enabled;
      retire.checked = s.autoRetire; interval.value = s.intervalSeconds; initialized = true;
    }
    const signature = JSON.stringify([s.characters, s.activeCharacter, s.selectedCharacter]);
    if (signature !== choiceSignature) {
      const previous = character.value;
      character.replaceChildren(new Option(s.characters.length ? 'Choose a character' : 'No characters loaded', ''));
      for (const c of s.characters) {
        const option = new Option(describe(c, s.activeCharacter), c.uuid);
        option.disabled = !c.hasProfessions; character.append(option);
      }
      character.value = [s.selectedCharacter, previous, s.activeCharacter].find(id =>
        id && s.characters.some(c => c.uuid === id && c.hasProfessions)) || '';
      choiceSignature = signature;
    }
    character.disabled = changing || !s.characters.length;
    q('select').disabled = changing || !character.value || character.value === s.selectedCharacter;
    q('connect').disabled = changing;
    q('save').disabled = changing;
    q('sync').disabled = changing || !s.player || !s.enabled || s.status === 'working';
    for (const root of [settings, crafting]) {
      const badge = q('badge', root);
      badge.textContent = statusLabel(s);
      badge.classList.toggle('psync-good', s.status === 'ready' && s.enabled && !!s.selectedCharacter);
      badge.classList.toggle('psync-warn', !!s.error || !s.enabled);
    }
    const rpm = (60 / s.intervalSeconds).toLocaleString(undefined, {maximumFractionDigits: 1});
    q('status').textContent = (s.username ? s.username + ' · ' : '') +
      'Every ' + s.intervalSeconds + 's (' + rpm + ' requests/minute) · Last successful read: ' +
      formatTime(s.lastSuccess) + (s.error ? ' · ' + s.error : '');
    const c = s.characters.find(x => x.uuid === s.selectedCharacter);
    q('character', crafting).textContent = c ?
      (s.username || s.player) + ' · ' + describe(c, s.activeCharacter) :
      'Connect and choose a character in Settings.';
    const tiles = q('grid', crafting);
    tiles.replaceChildren();
    for (const [key, label] of names) {
      const p = s.professions[key];
      const confirmed = s.selectedCharacter ? s.verifiedLevels[key] : undefined;
      const tile = document.createElement('div'); tile.className = 'psync-tile';
      const title = document.createElement('span'); title.className = 'psync-name'; title.textContent = label;
      const level = document.createElement('strong');
      const displayLevel = p ? Math.max(p.level, confirmed || 0) : confirmed;
      level.textContent = displayLevel == null ? '—' : 'Lv. ' + displayLevel;
      const xp = document.createElement('span'); xp.className = 'psync-xp';
      const percent = p && p.level === displayLevel && typeof p.xpPercent === 'number' ? p.xpPercent : null;
      xp.textContent = displayLevel >= 117 ? 'All recipes unlocked' : percent === null ? 'XP unavailable' : percent.toLocaleString(undefined, {maximumFractionDigits: 2}) + '% to next level';
      const bar = document.createElement('progress'); bar.max = 100; bar.value = percent || 0;
      bar.setAttribute('aria-label', label + ' progress to next level');
      if (percent === null) bar.hidden = true;
      tile.append(title, level, xp, bar); tiles.append(tile);
    }
    q('retired', crafting).textContent = s.autoClosed.length.toLocaleString() + ' brackets completed by API' + (!s.autoRetire ? ' · Auto-retirement off' : '');
    q('checked', crafting).textContent = s.lastSuccess ? 'Last API read: ' + formatTime(s.lastSuccess) + (s.lastKnown ? ' · Last known' : '') : '';
    const warning = q('warning', crafting);
    warning.textContent = s.message || s.error || '';
    warning.hidden = !warning.textContent;
  }
  async function get() {
    if (polling || changing) return;
    const serial = actionSerial; polling = true;
    try {
      const response = await fetch('/api/professions', {cache:'no-store'});
      if (!response.ok) throw new Error('Profession sync endpoint unavailable');
      const data = await response.json();
      if (!changing && serial === actionSerial) render(data);
    } catch (e) {
      if (!changing && serial === actionSerial) q('status').textContent = e.message;
    } finally { polling = false; }
  }
  async function action(body, success) {
    if (changing) return;
    changing = true; ++actionSerial; flash('');
    if (latest) render(latest);
    try {
      const response = await fetch('/api/action', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'Action failed');
      if (result.professionSync) {
        render(result.professionSync);
        if (body.action === 'profession_connect') enabled.checked = result.professionSync.enabled;
      }
      flash(success);
    } catch (e) { flash(e.message, true); }
    finally { changing = false; if (latest) render(latest); get(); }
  }
  q('connect').addEventListener('click', () => action({action:'profession_connect', player:player.value.trim()}, 'Character lookup scheduled.'));
  character.addEventListener('change', () => { q('select').disabled = changing || !character.value || character.value === latest?.selectedCharacter; });
  q('select').addEventListener('click', () => action({action:'profession_select', character:character.value}, 'Character selected. Completed brackets are reflected in the shopping list.'));
  q('save').addEventListener('click', () => {
    if (!interval.checkValidity() || !interval.value) return flash('Enter a whole number from 10 to 3600 seconds.', true);
    action({action:'profession_options', enabled:enabled.checked, autoRetire:retire.checked,
      intervalSeconds:Number(interval.value)}, 'Profession sync settings saved.');
  });
  q('sync').addEventListener('click', () => action({action:'profession_sync_now'}, 'Sync requested (subject to rate limit and retry cooldown).'));
  get(); setInterval(get, 2000);
})();


// BEGIN WYNN_CRAFT_EXPAND_V2
(() => {
  'use strict';
  // Read the already loaded dashboard state: no extra polling or API requests.
  const getState = () => typeof state !== 'undefined' ? state : null;
  const nf = new Intl.NumberFormat();
  const expanded = new Set();
  const stageRow = node => node?.closest?.('#stageList [data-stage]') || null;
  function element(tag, cls, str) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (str !== undefined) node.textContent = str;
    return node;
  }
  function draw(panel, stage) {
    const estimate = stage.closed ? 0 : Math.max(0, stage.crafts - stage.logged);
    const summary = element('div', 'wce-summary', stage.closed
      ? (stage.apiClosed ? 'Completed by profession sync' : 'Stage completed')
      : nf.format(estimate) + ' estimated crafts remaining');
    panel.replaceChildren(summary);
    if (stage.closed) {
      panel.append(element('p', 'wce-note', 'No remaining planned inputs.'));
      return;
    }
    const groups = element('div', 'wce-groups');
    function group(label, items) {
      if (!items?.length) return;
      const section = element('div', 'wce-group');
      const title = element('div', 'wce-group-heading');
      title.append(element('span', '', label), element('span', '', 'Required'));
      section.append(title);
      for (const item of items) {
        const raw = stage.remaining?.[item.key];
        // Never claim an unavailable count is zero.
        const amount = Number.isFinite(raw) ? Math.max(0, raw) : null;
        const line = element('div', 'wce-line' + (amount === 0 ? ' wce-zero' : ''));
        line.append(element('span', '', item.name),
          element('strong', '', amount === null ? '—' : nf.format(amount)));
        section.append(line);
      }
      groups.append(section);
    }
    group('Materials', stage.materials);
    group('Ingredients', stage.ingredients);
    panel.append(groups);
    panel.append(element('p', 'wce-note', estimate === 0 ?
      'Craft estimate reached. Close the bracket when you reach its target level.' :
      'Remaining plan quantities, before subtracting inventory or bank stock.'));
  }
  function update() {
    const list = document.getElementById('stageList');
    const stages = getState()?.stages;
    if (!list || !Array.isArray(stages)) return;
    const byId = new Map(stages.map(stage => [stage.id, stage]));
    for (const row of list.querySelectorAll('[data-stage]')) {
      const id = row.dataset.stage, stage = byId.get(id);
      if (!stage) continue;
      const open = expanded.has(id);
      const panelId = 'wce-details-' + id;
      row.classList.add('wce-stage');
      row.classList.toggle('wce-open', open);
      row.setAttribute('aria-expanded', String(open));
      row.setAttribute('aria-controls', panelId);
      let panel = row.nextElementSibling;
      if (panel?.id !== panelId) {
        panel = element('div', 'wce-details');
        panel.id = panelId;
        row.after(panel);
      }
      panel.hidden = !open;
      if (open) draw(panel, stage);
      else panel.replaceChildren();
    }
  }
  // Existing craft row selection still runs; capture only tracks expansion state.
  // It also handles Enter/Space through app.js's existing synthesized click.
  document.addEventListener('click', event => {
    const row = stageRow(event.target);
    if (!row) return;
    const control = event.target.closest('button,input,select,a');
    if (control && control !== row) return;
    const id = row.dataset.stage;
    if (!getState()?.stages?.some(stage => stage.id === id)) return;
    if (expanded.has(id)) expanded.delete(id);
    else expanded.add(id);
    // The original render replaces the stage rows. A microtask also covers
    // compatible customized renderers that leave the current rows in place.
    queueMicrotask(update);
  }, true);
  // Reapply expansion and current quantities after each existing app redraw.
  // Restore keyboard focus if the selected row was replaced.
  if (typeof renderCrafting === 'function') {
    const originalRenderCrafting = renderCrafting;
    renderCrafting = function (...args) {
      const focused = stageRow(document.activeElement)?.dataset.stage;
      const result = originalRenderCrafting.apply(this, args);
      update();
      if (focused && !stageRow(document.activeElement)) {
        const replacement = Array.from(document.querySelectorAll('#stageList [data-stage]'))
          .find(row => row.dataset.stage === focused);
        replacement?.focus({preventScroll: true});
      }
      return result;
    };
  }
  update();
})();
// END WYNN_CRAFT_EXPAND_V2


// BEGIN WYNN_SYNC_COUNTDOWN_V1
(() => {
  'use strict';
  // Use existing /api/state snapshots. No additional HTTP requests, and this
  // does not modify the profession-sync or crafting-render functions.
  const area = document.querySelector('.top-actions') || document.querySelector('.topbar');
  if (!area || document.getElementById('wsc-countdown')) return;
  const node = document.createElement('span');
  node.id = 'wsc-countdown';
  node.className = 'wsc-countdown';
  node.textContent = 'API sync: Connecting…';
  node.title = 'Wynncraft profession API sync';
  area.prepend(node);
  let snapshot = null, seenAt = performance.now(), deadline = null;
  let start = seenAt;
  function format(seconds) {
    if (seconds < 60) return seconds + 's';
    const minutes = Math.floor(seconds / 60), rest = seconds % 60;
    return minutes + 'm ' + String(rest).padStart(2, '0') + 's';
  }
  function show(text, mode = '', title = 'Wynncraft profession API sync') {
    if (node.textContent !== text) node.textContent = text;
    if (node.dataset.mode !== mode) node.dataset.mode = mode;
    if (node.title !== title) node.title = title;
  }
  function update() {
    const now = performance.now();
    const incoming = typeof state !== 'undefined' ? state?.professionSync : null;
    if (incoming && incoming !== snapshot) {
      snapshot = incoming;
      seenAt = now;
      deadline = typeof incoming.nextSyncInMs === 'number' && Number.isFinite(incoming.nextSyncInMs)
        ? now + Math.max(0, incoming.nextSyncInMs) : null;
    }
    // Avoid misleading countdowns when the dashboard server is stopped or
    // polling is unavailable. Allow ordinary browser/action delays.
    if (!snapshot) {
      show(now - start > 8000 ? 'API sync: Status unavailable' : 'API sync: Connecting…', 'muted');
      return;
    }
    if (now - seenAt > 8000) {
      show('API sync: Status unavailable', 'muted');
      return;
    }
    const s = snapshot;
    const last = s.lastSuccess ? new Date(s.lastSuccess).toLocaleTimeString() : 'Never';
    const title = 'Last successful Wynncraft API read: ' + last + (s.error ? '\n' + s.error : '');
    if (s.status === 'working') { show('API sync: Syncing…', 'active', title); return; }
    if (!s.player) { show('API sync: Not connected', 'muted', title); return; }
    if (!s.enabled) { show('API sync: Paused', 'muted', title); return; }
    if (deadline === null) { show('API sync: Status unavailable', 'muted', title); return; }
    const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
    if (remaining === 0) {
      show(s.error ? 'API retry due…' : 'API sync due…', s.error ? 'retry' : 'active', title);
    } else {
      show((s.error ? 'API retry in ' : 'API sync in ') + format(remaining), s.error ? 'retry' : '', title);
    }
  }
  update();
  setInterval(update, 250);
  document.addEventListener('visibilitychange', update);
})();
// END WYNN_SYNC_COUNTDOWN_V1
