// Shell UI primitives: context menus, panels, dialogs, toolbar, launcher.
const layer = () => document.getElementById('ws-ui');
let modal = null; // the open menu/panel/dialog (only one at a time)

export const isModalOpen = () => !!modal;
// The runtime recomputes the click-through input region whenever a modal opens or closes.
let modalChanged = () => {};
export const onModalChange = (fn) => { modalChanged = fn; };

export function closeModal() {
  if (!modal) return;
  const m = modal;
  modal = null;
  m.el.remove();
  m.onClose?.();
  modalChanged();
}

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c != null) el.append(c);
  return el;
}
export { h };

function openModal(el, { onClose, catcher = true } = {}) {
  closeModal();
  // A full-window catcher closes the modal on any outside click. While a modal is open
  // the runtime makes the whole window clickable, so the catcher actually receives it.
  const wrap = catcher ? h('div', { style: 'position:absolute;inset:0' }) : el;
  if (catcher) {
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) closeModal(); });
    wrap.addEventListener('contextmenu', (e) => { e.preventDefault(); if (e.target === wrap) closeModal(); });
    wrap.append(el);
  }
  layer().append(wrap);
  modal = { el: wrap, onClose };
  modalChanged();
  return el;
}
export { openModal }; // used by lib/navigator.js

// Esc closes the open menu/dialog and nothing else: preventDefault tells the runtime it was handled.
addEventListener('keydown', (e) => { if (e.key === 'Escape' && modal) { closeModal(); e.preventDefault(); } });

/** items: {label, icon, action, danger} | 'sep' | {label, kind:'label'} | {kind:'seg', options:[{label,value}], value, onChange} */
export function menu(x, y, items, opts = {}) {
  const el = h('div', { class: 'ws-menu' });
  for (const it of items) {
    if (!it) continue;
    if (it === 'sep') { el.append(h('div', { class: 'ws-menu-sep' })); continue; }
    if (it.kind === 'label') { el.append(h('div', { class: 'ws-menu-label' }, it.label)); continue; }
    if (it.kind === 'seg') {
      const seg = h('div', { class: 'ws-seg' });
      for (const o of it.options) {
        seg.append(h('button', {
          class: o.value === it.value ? 'on' : '',
          onclick: () => { it.onChange(o.value); closeModal(); },
        }, o.label));
      }
      el.append(seg);
      continue;
    }
    // keepOpen: a toggle that stays open and updates in place; its action returns the new {icon, label} (WS-18).
    const ico = h('span', { class: 'ico' }, it.icon || ''), lab = h('span', {}, it.label);
    el.append(h('div', {
      class: 'ws-menu-item' + (it.danger ? ' danger' : ''),
      onclick: () => {
        if (!it.keepOpen) { closeModal(); it.action?.(); return; }
        const next = it.action?.() || {};
        if (next.icon != null) ico.textContent = next.icon;
        if (next.label != null) lab.textContent = next.label;
      },
    }, ico, lab));
  }
  openModal(el, opts);
  const r = { width: el.offsetWidth, height: el.offsetHeight };   // layout size: the pop-in animation scales the box
  if (opts.anchor) {   // a button: open above it (below if there's no room), on its side of the screen, never over it
    const a = opts.anchor;
    x = a.left + a.width / 2 > innerWidth / 2 ? a.right - r.width : a.left;
    y = a.top - r.height - 8 >= 6 ? a.top - r.height - 8 : a.bottom + 8;
  }
  el.style.left = Math.max(6, Math.min(x, innerWidth - r.width - 6)) + 'px';
  el.style.top = Math.max(6, Math.min(y, innerHeight - r.height - 6)) + 'px';
  return el;
}

/** The ✦ Widgets panel. opts.count(w, variant) → copies on the desktop; opts.remove(w, variant) removes the newest
    copy; opts.hasData(w, variant) → that copy has saved data (asks first). Without opts.count it's a plain Add list. */
export function gallery(widgets, onAdd, opts = {}) {
  const list = h('div', { class: 'list' });
  // A widget with variants gets one card per variant.
  const entries = widgets.flatMap((w) => (w.variants?.length
    ? w.variants.map((v) => ({ w, variant: v.id, name: v.name, description: v.description, icon: v.icon }))
    : [{ w, variant: null, name: w.name, description: w.description, icon: w.icon }]))
    .sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));   // "fsck" among the f's, not after "System" (WS-18)
  let asking = null;   // the entry whose newest copy waits for "Remove" (it has saved data)
  const render = () => list.replaceChildren(...entries.map(card));
  const add = (e) => { Promise.resolve(onAdd(e.w, e.variant)).then(render); render(); };
  const remove = (e) => { asking = null; opts.remove(e.w, e.variant); render(); };
  function controls(e) {
    const n = opts.count ? opts.count(e.w, e.variant) : 0;
    const single = e.w.multiInstance === false;
    if (asking === e) {
      return [h('span', { class: 'ws-count-ask' }, 'Its saved data goes too.'),
        h('button', { class: 'ws-btn2', onclick: () => { asking = null; render(); } }, 'Keep'),
        h('button', { class: 'ws-btn2 danger', onclick: () => remove(e) }, 'Remove')];
    }
    if (!n) return [h('button', { class: 'ws-btn2 primary', onclick: () => add(e) }, 'Add')];
    const minus = h('button', { class: 'ws-btn2 ws-count-btn', title: n > 1 ? 'Remove the newest copy' : 'Remove it from the desktop',
      onclick: () => { if (opts.hasData?.(e.w, e.variant)) { asking = e; render(); } else remove(e); } }, '×');
    if (single) return [h('span', { class: 'ws-count-on' }, 'On desktop'), minus];
    return [minus, h('b', { class: 'ws-count', title: `${n} on the desktop` }, String(n)),
      h('button', { class: 'ws-btn2 ws-count-btn', title: 'Add another', onclick: () => add(e) }, '+')];
  }
  function card(e) {
    const icon = /\.(png|svg|webp|jpe?g|gif)$/i.test(e.icon)
      ? h('img', { src: `/w/${e.w.id}/${e.w._version}/${e.icon}`, alt: '' })
      : e.icon;
    return h('div', { class: 'ws-card' },
      h('div', { class: 'icon' }, icon),
      h('div', { class: 'meta' }, h('b', {}, e.name), h('span', {}, e.description || e.w.id)),
      h('div', { class: 'ws-count-row' }, controls(e)));
  }
  render();
  const el = h('div', { class: 'ws-panel' },
    h('header', {}, 'Widgets', h('button', { class: 'ws-btn2', onclick: closeModal }, 'Done')),
    list);
  return openModal(el, opts);
}

/** fields: manifest.settings; values: current; onSave(newValues) */
export function settingsDialog(title, fields, values, onSave) {
  const inputs = {};
  const rows = fields.map((f) => {
    const v = values[f.key] ?? f.default;
    let input;
    if (f.type === 'boolean') input = h('input', { type: 'checkbox', checked: !!v });
    else if (f.type === 'number' && f.min != null && f.max != null) {
      // A range slider shows its value next to it (WS-18).
      const out = h('output', { class: 'ws-field-val' }, String(v));
      input = h('input', { type: 'range', min: f.min, max: f.max, step: f.step ?? 1, value: v });
      input.addEventListener('input', () => { out.textContent = input.value; });
      inputs[f.key] = [f, input];
      return h('label', { class: 'ws-field' }, h('span', {}, f.label || f.key), h('span', { class: 'ws-field-range' }, input, out));
    } else if (f.type === 'number') input = h('input', { type: 'number', min: f.min, max: f.max, step: f.step ?? 1, value: v });
    else if (f.type === 'select') input = h('select', {}, (f.options || []).map((o) => {
      const val = typeof o === 'object' ? o.value : o;
      return h('option', { value: val, selected: String(val) === String(v) }, typeof o === 'object' ? o.label : o);
    }));
    else if (f.type === 'color') input = h('input', { type: 'color', value: v || '#4f8cff' });
    else input = h('input', { type: 'text', value: v ?? '' });
    inputs[f.key] = [f, input];
    return h('label', { class: 'ws-field' }, h('span', {}, f.label || f.key), input);
  });
  const read = () => Object.fromEntries(Object.entries(inputs).map(([k, [f, i]]) => [k,
    f.type === 'boolean' ? i.checked : f.type === 'number' ? Number(i.value) : i.value]));
  const el = h('div', { class: 'ws-dialog' }, h('h3', {}, title), rows,
    h('div', { class: 'actions' },
      h('button', { class: 'ws-btn2', onclick: closeModal }, 'Cancel'),
      h('button', { class: 'ws-btn2 primary', onclick: () => { onSave(read()); closeModal(); } }, 'Save')));
  const wrap = h('div', { class: 'ws-dialog-wrap' }, el);
  wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) closeModal(); });
  return openModal(wrap, { catcher: false });
}

let toolbarEl = null;
export function toolbar(show, { onAdd, onDone } = {}) {
  toolbarEl?.remove();
  toolbarEl = null;
  if (!show) return;
  toolbarEl = h('div', { class: 'ws-toolbar' },
    h('b', {}, 'Editing widgets'),
    h('button', { class: 'ws-btn2', onclick: onAdd }, '＋ Add widget'),
    h('button', { class: 'ws-btn2 primary', onclick: onDone }, 'Done'));
  layer().append(toolbarEl);
}

/** A small dismissible hint pinned near an element (first-run guidance). */
export function tip(anchor, text, onDone) {
  const r = anchor.getBoundingClientRect();
  const el = h('div', { class: 'ws-tip' }, h('div', {}, text), h('button', { class: 'ws-btn2 primary', onclick: () => { el.remove(); onDone?.(); } }, 'Got it'));
  layer().append(el);
  const t = el.getBoundingClientRect();
  el.style.left = Math.max(8, Math.min(r.right - t.width, innerWidth - t.width - 8)) + 'px';
  el.style.top = Math.max(8, r.top - t.height - 12) + 'px';
  return el;
}

export function helpDialog() {
  const rows = [
    ['✦ Widgets (bottom right)', 'add widgets, the Navigator, edit layout, themes, hide all'],
    ['Right-click a widget', 'its menu: settings, look, expand, remove'],
    ['Drag any empty spot', 'move a widget (or Ctrl+drag anywhere on it)'],
    ['Bottom-right corner', 'resize'],
    ['Esc', 'leave full screen or edit mode'],
    ['Terminal', 'widgetctl --help (add, theme, install, send …)'],
  ];
  const el = h('div', { class: 'ws-dialog' }, h('h3', {}, 'Help & shortcuts'),
    ...rows.map(([k, v]) => h('div', { class: 'ws-field' }, h('b', {}, k), h('span', {}, v))),
    h('div', { class: 'actions' }, h('button', { class: 'ws-btn2 primary', onclick: closeModal }, 'Close')));
  const wrap = h('div', { class: 'ws-dialog-wrap' }, el);
  wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) closeModal(); });
  return openModal(wrap, { catcher: false });
}

export function launcher(corner, onClick) {
  const pos = { 'bottom-right': 'right:10px;bottom:10px', 'bottom-left': 'left:10px;bottom:10px',
    'top-right': 'right:10px;top:10px', 'top-left': 'left:10px;top:10px' }[corner] || 'right:10px;bottom:10px';
  const el = h('button', { class: 'ws-launcher', style: pos, title: 'Widgets: add, edit, themes, Navigator, help' }, '✦', h('span', {}, 'Widgets'));
  el.addEventListener('click', (e) => onClick(e, el));
  layer().append(el);
  return el;
}
