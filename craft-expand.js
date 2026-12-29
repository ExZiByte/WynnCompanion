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
