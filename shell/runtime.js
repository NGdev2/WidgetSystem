// WidgetSystem web runtime: places widget frames, builds each widget's ctx API,
// handles edit mode / menus / glass / effects, and tells the host where input is needed.
import { call, listen, log, HOST } from './lib/bridge.js';
import { Particles } from './lib/particles.js';
import { blurredWallpaper } from './lib/glass.js';
import * as ui from './lib/ui.js';
import { micro } from './lib/micro.js';
import { createTickets } from './lib/sheet.js';
import { createPokes } from './lib/pokes.js';
import { openNavigator, refreshNavigator } from './lib/navigator.js';

const $ = (s) => document.querySelector(s);
const desk = $('#ws-desk');
const overlayLayer = $('#ws-overlay');            // back layer (behind an expanded widget)
const overlayFront = $('#ws-overlay-front');      // front layer
const bubbleLayer = $('#ws-bubbles');
const bubbleBack = $('#ws-bubbles-back');
const particles = new Particles($('#ws-particles'));
const particlesBack = new Particles($('#ws-particles-back'));

const S = {
  widgets: new Map(),     // widget id -> manifest
  instances: new Map(),   // instance id -> Instance
  theme: { dark: false, name: 'glass' },
  systemDark: false,      // GNOME light/dark preference (themes may ignore it)
  themes: [],             // available theme packs (themes/*/theme.json)
  themePack: { id: 'glass', frame: {} },
  config: {},
  host: null,             // {origin, monitor, size} when running in the desktop host
  edit: false,
  hidden: false,
  glassUrl: null,
  pointer: { x: -1, y: -1 },
  pointerTracking: false,
  focused: null,          // instance id that last got a click (or asked for focus): receives key events
};
const GRID = 8;
const INTERACTIVE = 'button,input,textarea,select,a,label,[contenteditable="true"],[data-ws-nodrag],.ws-resize';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const uid = (w) => `${w}-${Math.random().toString(36).slice(2, 7)}`;

if (HOST === 'browser') document.body.classList.add('ws-browser');
window.__wsState = S; // read-only introspection for `widgetctl eval` tests
// Opt-in performance counters for tools/perf (shell URL with ?perf). Off: perf is null and costs nothing.
const perf = new URLSearchParams(location.search).has('perf') ? (await import('./lib/perf.js')).createPerf() : null;

// ---------------------------------------------------------------- storage
const stores = new Map(); // scope -> {data, timer}
async function loadStore(scope) {
  if (!stores.has(scope)) stores.set(scope, { data: await call('storage.get', { scope }).catch(() => ({})), timer: 0 });
  return stores.get(scope);
}
function storageApi(scope, inst) {
  const st = stores.get(scope);
  // Widget-wide storage: tell the other instances of the same widget what changed.
  const notify = (key) => {
    if (!scope.startsWith('w-')) return;
    queueMicrotask(() => {
      for (const i of S.instances.values())
        if (i !== inst && i.mounted && 'w-' + i.manifest.id === scope) i.emit('shared', { key });
    });
  };
  const save = () => {
    clearTimeout(st.timer);
    st.timer = setTimeout(() => call('storage.set', { scope, data: st.data }), 400);
  };
  return {
    get: (k, d) => (k in st.data ? st.data[k] : d),
    set: (k, v) => { st.data[k] = v; save(); notify(k); return v; },
    delete: (k) => { delete st.data[k]; save(); notify(k); },
    all: () => ({ ...st.data }),
  };
}

// ---------------------------------------------------------------- layout persistence
let saveTimer = 0, layoutTimer = 0;
function saveLayout() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const instances = [...S.instances.values()].map((i) => i.cfg);
    call('layout.save', { layout: { version: 1, instances } });
  }, 300);
  clearTimeout(layoutTimer);
  layoutTimer = setTimeout(() => broadcast('layout', snapshot()), 60);
  scheduleRegion();
}
const snapshot = () => [...S.instances.values()].map((i) => ({
  id: i.id, widget: i.manifest.id, rect: i.rect(), expanded: !!i.cfg.expanded,
}));
function broadcast(name, payload) { for (const i of S.instances.values()) i.emit(name, payload); }
const tickets = createTickets({ S, broadcast: (n, p) => broadcast(n, p), rimsEl: document.getElementById('ws-rims') });

// ---------------------------------------------------------------- geometry helpers
function geometry() {
  const h = S.host;
  return h ? { ox: h.origin.x - h.monitor.x, oy: h.origin.y - h.monitor.y, mw: h.monitor.w, mh: h.monitor.h }
    : { ox: 0, oy: 0, mw: innerWidth, mh: innerHeight };
}

function makeLink(href) {
  const l = document.createElement('link');
  l.rel = 'stylesheet';
  l.href = href;
  l.loaded = new Promise((res) => { l.onload = res; l.onerror = res; setTimeout(res, 1500); });
  return l;
}
const themeKitHref = () => (S.themePack.kit ? `/themes/${S.themePack.id}/${S.themePack.kit}` : '');

// Every shadow root gets: base kit, the theme's kit (swappable), then the widget's own styles.
function styleLinks(manifest) {
  const kit = makeLink(themeKitHref() || 'data:text/css,');
  kit.dataset.themeKit = '';
  return [makeLink('/shell/kit.css'), kit, ...manifest.styles.map((s) => makeLink(`/w/${manifest.id}/${manifest._version}/${s}`))];
}

const ICONS = {
  expand: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M10 2.5h3.5V6M6 13.5H2.5V10M13.5 2.5 9 7M2.5 13.5 7 9"/></svg>',
  collapse: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M13 7H9V3M3 9h4v4M9 7l4.5-4.5M7 9l-4.5 4.5"/></svg>',
  more: '<svg viewBox="0 0 16 16" fill="currentColor"><circle cx="3.5" cy="8" r="1.5"/><circle cx="8" cy="8" r="1.5"/><circle cx="12.5" cy="8" r="1.5"/></svg>',
};

// ---------------------------------------------------------------- Instance
// An instance whose widget isn't available (a broken manifest, an unmounted dev folder) keeps its
// place, size, settings and storage as a placeholder frame, and comes back when the widget does (WS-5).
const missingManifest = (id) => ({
  id, name: id, missing: true, icon: '🧩', entry: null, styles: [], variants: [], settings: [], permissions: [],
  expandable: false, multiInstance: false, _version: '0', _builtin: false, size: { minW: 60, minH: 40, resizable: false },
  frame: { look: 'glass', showTitle: false, border: true, shadow: true, radius: 18, padding: 14, overflow: 'hidden', controls: true },
});

let mountCounter = 0;
class Instance {
  constructor(cfg) {
    this.cfg = cfg;
    this.id = cfg.id;
    this.manifest = S.widgets.get(cfg.widget) || missingManifest(cfg.widget);
    this.listeners = new Map();
    this.disposers = [];
    this.menuItems = [];
    this.interactive = new Set();
    this.captured = new Set();
    this.overlayHosts = {};     // layer -> {host, root}
    this.actors = new Set();
    this.bubbles = new Map();   // channel -> bubble handle
    this.protect = [];
    this.build();
  }

  get variant() { return (this.manifest.variants || []).find((v) => v.id === this.cfg.variant) || null; }
  get size() { return { ...this.manifest.size, ...(this.variant?.size || {}) }; }
  get displayName() { return this.variant?.name || this.manifest.name; }
  get style() { return { ...this.manifest.frame, ...(this.variant?.frame || {}), ...(this.cfg.style || {}) }; }
  get settings() {
    const defs = Object.fromEntries((this.manifest.settings || []).map((s) => [s.key, s.default]));
    return { ...defs, ...(this.variant?.settings || {}), ...(this.cfg.settings || {}) };
  }
  rect() {
    return this.cfg.expanded ? { x: 0, y: 0, w: innerWidth, h: innerHeight }
      : { x: this.cfg.x, y: this.cfg.y, w: this.cfg.w, h: this.cfg.h };
  }

  build() {
    const el = (this.el = document.createElement('div'));
    el.className = 'ws-frame';
    el.dataset.id = this.id;
    el.innerHTML = `
      <div class="ws-bg"><div class="ws-bg-img"></div></div>
      <div class="ws-body">
        <div class="ws-titlebar"><span class="ws-title"></span></div>
        <div class="ws-content"></div>
      </div>
      <div class="ws-controls">
        <button class="ws-ctl" data-act="expand" title="Expand">${ICONS.expand}</button>
        <button class="ws-ctl" data-act="menu" title="Options">${ICONS.more}</button>
      </div>
      <div class="ws-resize"></div>
      <div class="ws-editcover"><button class="ws-edit-x" title="Remove">×</button><span class="ws-edit-name"></span></div>
      <svg class="ws-edge" aria-hidden="true"></svg>`;
    this.edge = el.querySelector('.ws-edge');
    this.bgImg = el.querySelector('.ws-bg-img');
    this.titleEl = el.querySelector('.ws-title');
    el.querySelector('.ws-edit-name').textContent = this.displayName;
    el.querySelector('[data-act=expand]').onclick = () => this.toggleExpand();
    el.querySelector('[data-act=menu]').onclick = (e) => {
      const r = e.currentTarget.getBoundingClientRect();
      frameMenu(this, r.left, r.bottom + 6);
    };
    el.querySelector('.ws-edit-x').onclick = (e) => { e.stopPropagation(); this.close(); };
    el.addEventListener('contextmenu', (e) => { e.preventDefault(); frameMenu(this, e.clientX, e.clientY); });
    el.querySelector('.ws-titlebar').addEventListener('dblclick', () => this.toggleExpand());
    el.addEventListener('pointerdown', (e) => this.onPointerDown(e), true);
    el.addEventListener('animationend', (e) => { if (e.target === el && e.animationName === 'ws-pop') el.classList.add('ws-entered'); });
    desk.append(el);
    this.applyStyle();
    this.applyRect();
  }

  applyStyle() {
    const s = this.style;
    const d = this.el.dataset;
    d.look = s.look;
    d.border = String(s.look !== 'clear' && !!s.border);
    d.shadow = String(s.look !== 'clear' && !!s.shadow);
    d.title = String(s.look !== 'clear' && !!s.showTitle);
    d.overflow = s.overflow === 'visible' ? 'visible' : 'hidden';
    d.resizable = String(this.size.resizable !== false);
    d.controls = String(s.controls !== false);
    this.el.style.setProperty('--r', (this.cfg.expanded ? 0 : s.radius) + 'px');
    this.el.style.setProperty('--pad', s.padding + 'px');
    if (s.tint) this.el.style.setProperty('--tint', s.tint); else this.el.style.removeProperty('--tint');
    this.titleEl.textContent = s.title || this.displayName;
    this.el.querySelector('[data-act=expand]').style.display = this.manifest.expandable ? '' : 'none';
    this.el.querySelector('[data-act=expand]').innerHTML = this.cfg.expanded ? ICONS.collapse : ICONS.expand;
    this.applyGlass();
  }

  applyRect() {
    const r = this.rect();
    Object.assign(this.el.style, { left: r.x + 'px', top: r.y + 'px', width: r.w + 'px', height: r.h + 'px' });
    this.applyGlass();
    this.applyEdge();
  }

  // Cut-corner frame line for chamfer themes: an exact-pixel SVG, redrawn only when the size changes.
  applyEdge() {
    const f = S.themePack.frame || {};
    if (f.shape !== 'chamfer') { if (this.edgeKey) { this.edge.innerHTML = ''; this.edgeKey = ''; } return; }
    const { w, h } = this.rect();
    const c = f.cut || 14;
    const key = `${w}x${h}x${c}`;
    if (key === this.edgeKey) return;
    this.edgeKey = key;
    this.edge.setAttribute('viewBox', `0 0 ${w} ${h}`);
    this.edge.innerHTML = `<path class="line" d="M.5 .5H${w - c}L${w - 0.5} ${c}V${h - 0.5}H${c}L.5 ${h - c}Z"/>`
      + `<path class="tab" d="M${w - c - 9} 0H${w - c}L${w} ${c}V${c + 9}Z"/>`
      + `<path class="tick" d="M${c + 4} ${h - 1}H${c + 34}"/>`;
  }

  // Swap the theme kit in this widget's shadow roots and tell its CSS which theme is active.
  applyThemeKit() {
    const href = themeKitHref() || 'data:text/css,';
    const hosts = Object.values(this.overlayHosts);
    for (const sh of [this.shadow, ...hosts.map((o) => o.host.shadowRoot)]) {
      const link = sh?.querySelector('link[data-theme-kit]');
      if (link && link.getAttribute('href') !== href) link.setAttribute('href', href);
    }
    for (const r of [this.root, ...hosts.map((o) => o.root)]) if (r) r.dataset.theme = S.themePack.id;
  }

  applyGlass() {
    if (this.style.look !== 'glass' || !S.glassUrl) { this.bgImg.style.backgroundImage = ''; return; }
    const g = geometry();
    const r = this.rect();
    Object.assign(this.bgImg.style, {
      backgroundImage: `url("${S.glassUrl}")`,
      left: -(g.ox + r.x) + 'px', top: -(g.oy + r.y) + 'px', width: g.mw + 'px', height: g.mh + 'px',
    });
  }

  emit(name, payload) {
    for (const fn of this.listeners.get(name) || []) {
      try { fn(payload); } catch (e) { reportError(this, e); }
    }
  }

  // ---- lifecycle
  async mount() {
    const m = this.manifest;
    const old = this.el.querySelector('.ws-content');
    const content = old.cloneNode(false); // fresh element => fresh shadow root on remount
    old.replaceWith(content);
    this.contentEl = content;
    this.shadow = content.attachShadow({ mode: 'open' });
    const links = styleLinks(m);
    this.shadow.append(...links);
    this.root = document.createElement('div');
    this.root.className = 'ws-root';
    this.root.dataset.theme = S.themePack.id;
    this.shadow.append(this.root);
    perf?.observe(this.shadow, this.id);
    this.disposers = [];
    this.listeners = new Map();
    this.menuItems = [];
    this.interactive = new Set();
    this.captured = new Set();
    this.actors = new Set();
    this.protect = [];
    this.tearable = true;
    this.mounted = true;
    this.mountSeq = Date.now() * 1000 + (mountCounter = (mountCounter + 1) % 1000);   // WS-1: grows across reloads too

    // Not while the frames are out of rendering (hidden: 0×0), and not the same size again on show (WS-4).
    let seen = '';
    const ro = new ResizeObserver(([e]) => {
      const { width: w, height: h } = e.contentRect, key = `${w}x${h}`;
      if (document.body.classList.contains('ws-asleep') || key === seen) return;
      seen = key;
      this.emit('resize', { w, h });
    });
    ro.observe(content);
    this.disposers.push(() => ro.disconnect());
    if (m.missing) { this.showMissing(); return; }

    try {
      await Promise.all([...links.map((l) => l.loaded), loadStore('i-' + this.id), loadStore('w-' + m.id)]);
      const mod = await import(`/w/${m.id}/${m._version}/${m.entry}`);
      const mountFn = mod.mount || mod.default?.mount || (typeof mod.default === 'function' ? mod.default : null);
      this.unmountFn = mod.unmount || mod.default?.unmount;
      if (!mountFn) throw new Error(`${m.entry} must export mount(ctx)`);
      this.ctx = makeCtx(this);
      const ret = await mountFn(this.ctx);
      if (typeof ret === 'function') this.disposers.push(ret);
    } catch (e) {
      this.showError(e);
    }
  }

  unmount() {
    if (!this.mounted) return;
    this.mounted = false;
    try { this.unmountFn?.(this.ctx); } catch (e) { reportError(this, e); }
    const disposers = this.disposers;   // swapped out first: tracked cleanups remove themselves from the live list
    this.disposers = [];
    for (const d of disposers.reverse()) { try { d(); } catch (e) { reportError(this, e); } }
    for (const o of Object.values(this.overlayHosts)) o.host.remove();
    this.overlayHosts = {};
    this.actors.clear();
    for (const b of [...this.bubbles.values()]) b.close();
    tickets.instanceGone(this);
    if (this.cap) { // WS-1: retire this mount's capability key
      this.cap.then((cap) => call('instance.revoke', { cap }), () => {}).catch(() => {});
      this.cap = null;
    }
    updatePointerTracking();
  }

  async remount() {
    this.unmount();
    this.manifest = S.widgets.get(this.cfg.widget) || this.manifest;
    this.el.querySelector('.ws-edit-name').textContent = this.displayName;   // a placeholder came back (WS-5)
    this.applyStyle();
    await this.mount();
  }

  showMissing() {
    const box = document.createElement('div');
    box.style.cssText = 'height:100%;display:flex;flex-direction:column;justify-content:center;gap:6px;text-align:center;font-size:12px;color:var(--ws-fg-muted)';
    const b = document.createElement('b');
    b.style.cssText = 'color:var(--ws-fg-strong);font-size:13px';
    b.textContent = `“${this.cfg.widget}” isn't available`;
    const p = document.createElement('span');
    p.textContent = 'Its place and settings are kept. It comes back when the widget is found again.';
    box.append(b, p);
    this.root.replaceChildren(box);
  }

  showError(e) {
    reportError(this, e);
    fileErrorTicket(this, e);
    const box = document.createElement('div');
    box.className = 'ws-error';
    box.textContent = `${this.manifest.name} failed to load:\n${e?.stack || e}`;
    const btn = document.createElement('button');
    btn.textContent = 'Reload';
    btn.className = 'ws-btn';
    btn.onclick = () => this.remount();
    box.append(document.createElement('br'), btn);
    this.root.replaceChildren(box);
  }

  // ---- frame operations
  resize(w, h) {
    const s = this.size;
    this.cfg.w = Math.round(clamp(w, s.minW || 60, s.maxW || innerWidth));
    this.cfg.h = Math.round(clamp(h, s.minH || 40, s.maxH || innerHeight));
    // A widget that sizes itself is kept whole on screen from now on, after screen changes too, until the user moves
    // or resizes it (WS-7, WS-31): 7D on a big screen fits without moving, but must come back whole on a smaller one.
    this.cfg.fit = 'full';
    const moved = this.fitOnScreen('full');
    this.applyRect();
    if (moved) this.emit('move', { x: this.cfg.x, y: this.cfg.y });
    saveLayout();
  }

  // Keeps the frame reachable. cfg.home keeps where the user put it, so the frame goes back once that fits again
  // (7D → PLAN, the bigger monitor returns); cfg.fit remembers which rule applies.
  //  'full'   (once the widget resized itself, WS-7; kept until the user moves or resizes it, WS-31): the whole
  //           frame on screen when it fits.
  //  'screen' (boot, monitor or resolution change, WS-6): a frame the user could still reach by dragging (a 40 px
  //           strip and its title row on screen) stays where it is, even if parked half off screen on purpose.
  //           One that can't be reached comes fully on screen, so it (and e.g. Mochi's nest) is easy to find.
  fitOnScreen(mode = this.cfg.fit || 'screen') {
    const home = this.cfg.home || { x: this.cfg.x, y: this.cfg.y };
    const { w, h } = this.cfg;
    const reachable = home.x >= 40 - w && home.x <= innerWidth - 40 && home.y >= 0 && home.y <= innerHeight - 30;
    const keep = mode === 'screen' && reachable;
    const x = Math.round(keep ? home.x : clamp(home.x, 0, Math.max(0, innerWidth - w)));
    const y = Math.round(keep ? home.y : clamp(home.y, 0, Math.max(0, innerHeight - h)));
    // Back at home: forget home, but a 'full' fit (WS-7) stays until the user moves or resizes the frame, so a
    // 7D Week Plan is fitted whole again after the next screen change instead of hanging off the edge (WS-31).
    if (x !== home.x || y !== home.y) { this.cfg.home = home; this.cfg.fit = mode; }
    else { delete this.cfg.home; if (this.cfg.fit !== 'full') delete this.cfg.fit; }
    const moved = x !== this.cfg.x || y !== this.cfg.y;
    this.cfg.x = x; this.cfg.y = y;
    return moved;
  }

  moveTo(x, y) {
    delete this.cfg.home; delete this.cfg.fit;   // placed on purpose: this is home now
    this.cfg.x = Math.round(clamp(x, -this.cfg.w + 40, innerWidth - 40));
    this.cfg.y = Math.round(clamp(y, 0, innerHeight - 30));
    this.applyRect();
    this.emit('move', { x: this.cfg.x, y: this.cfg.y });
    saveLayout();
  }

  setExpanded(on) {
    if (on && !this.manifest.expandable) return;
    if (!!this.cfg.expanded === on) return;
    if (on) {
      // One full-screen widget at a time; it takes keyboard focus so Esc and typing work.
      for (const i of S.instances.values()) if (i !== this) i.setExpanded(false);
      focusInstance(this);
    }
    this.cfg.expanded = on;
    this.el.classList.add('ws-animate');
    this.el.classList.toggle('ws-expanded', on);
    this.applyStyle();
    this.applyRect();
    setTimeout(() => this.el.classList.remove('ws-animate'), 400);
    this.emit(on ? 'expand' : 'collapse');
    tickets.sheetChanged(this, on);
    updateExitPill();
    saveLayout();
  }
  toggleExpand() { this.setExpanded(!this.cfg.expanded); }

  setStyle(partial) {
    this.cfg.style = { ...(this.cfg.style || {}), ...partial };
    this.applyStyle();
    saveLayout();
  }

  setSettings(values) {
    this.cfg.settings = { ...(this.cfg.settings || {}), ...values };
    this.emit('settings', this.settings);
    saveLayout();
  }

  close() {
    this.unmount();
    this.el.classList.add('ws-closing');
    setTimeout(() => this.el.remove(), 300);
    S.instances.delete(this.id);
    call('storage.delete', { scope: 'i-' + this.id });
    stores.delete('i-' + this.id);
    saveLayout();
  }

  // ---- drag / resize
  onPointerDown(e) {
    if (e.button !== 0) return;
    const path = e.composedPath();
    const onResize = e.target.classList?.contains('ws-resize');
    if (this.cfg.expanded) return;
    const inTitle = path.some((n) => n.classList?.contains('ws-titlebar'));
    const onControl = path.some((n) => n.classList?.contains('ws-ctl') || n.classList?.contains('ws-edit-x'));
    // A drag handle starts a drag unless the press began on something clickable inside it.
    const hIdx = path.findIndex((n) => n.hasAttribute?.('data-ws-drag'));
    const handle = hIdx >= 0 && !path.slice(0, hIdx).some((n) => n.matches?.('button,input,textarea,select,a,[data-ws-nodrag]'));
    if (onControl) return;
    if (!(onResize || S.edit || inTitle || handle || e.ctrlKey)) {
      // Drag from any empty spot: armed now, started only after the pointer travels a few px, so
      // clicks still work. Widgets with their own drag-and-drop set frame.dragAnywhere: false.
      const interactive = path.some((n) => n.matches?.(INTERACTIVE));
      if (this.style.dragAnywhere === false || interactive) return;
      const sx = e.clientX, sy = e.clientY;
      const arm = (ev) => {
        if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 6) return;
        disarm();
        this.startDrag(e, false, ev);
      };
      const disarm = () => { removeEventListener('pointermove', arm, true); removeEventListener('pointerup', disarm, true); };
      addEventListener('pointermove', arm, true);
      addEventListener('pointerup', disarm, true);
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    this.startDrag(e, onResize);
  }

  startDrag(e, onResize, current = null) {
    // pointer position and the frame's rect at press time (kept separate: mixing them made the
    // frame jump so its corner sat under the cursor, and resizes jump to the maximum)
    const start = { px: e.clientX, py: e.clientY, x: this.cfg.x, y: this.cfg.y, w: this.cfg.w, h: this.cfg.h };
    const snap = (v) => (S.edit ? Math.round(v / GRID) * GRID : Math.round(v));
    try { this.el.setPointerCapture(e.pointerId); } catch { /* pointer already released */ }
    this.el.classList.add('ws-dragging');
    const move = (ev) => {
      const dx = ev.clientX - start.px, dy = ev.clientY - start.py;
      if (onResize) {
        const s = this.size;
        this.cfg.w = clamp(snap(start.w + dx), s.minW || 60, s.maxW || innerWidth);
        this.cfg.h = clamp(snap(start.h + dy), s.minH || 40, s.maxH || innerHeight);
      } else {
        this.cfg.x = clamp(snap(start.x + dx), -start.w + 40, innerWidth - 40);
        this.cfg.y = clamp(snap(start.y + dy), 0, innerHeight - 30);
      }
      this.applyRect();
    };
    const up = () => {
      this.el.removeEventListener('pointermove', move);
      this.el.removeEventListener('pointerup', up);
      this.el.removeEventListener('pointercancel', up);
      this.el.classList.remove('ws-dragging');
      delete this.cfg.home; delete this.cfg.fit;   // the user placed or sized it: this is home now
      if (!onResize) this.emit('move', { x: this.cfg.x, y: this.cfg.y });
      saveLayout();
    };
    this.el.addEventListener('pointermove', move);
    this.el.addEventListener('pointerup', up);
    this.el.addEventListener('pointercancel', up);
    if (current) move(current);
  }
}

// ---------------------------------------------------------------- animation loops (ctx.raf)
// Every changed frame recomposites the whole full-screen layer, so widgets cap their frame rate.
// Between frames a loop sleeps on a timer and asks for an animation frame only when the next one is
// due: a 40 fps loop wakes the page 40 times a second, not at every vsync (WS-19). While widgets are
// hidden every loop is parked (no timer, no frame request) until they are shown again (WS-4).
const loops = new Set();
function animLoop(fn, fps, onError, inst = null) {
  const step = 1000 / Math.max(1, fps);
  const L = { id: 0, timer: 0, last: performance.now(), due: 0 };
  L.due = L.last;
  const tick = (t) => {
    L.id = 0;
    if (!loops.has(L) || S.hidden) return;
    if (t < L.due - 4) { schedule(); return; }          // an early frame: wait for the due one
    L.due = Math.max(L.due + step, t + step / 2);        // keeps the average rate, no burst after a stall
    const dt = Math.min(0.1, (t - L.last) / 1000);
    L.last = t;
    try { fn(dt, t); } catch (e) { stop(); onError(e); return; }
    for (const b of liveBubbles) if (b.inst === inst) b.place();   // this widget's bubbles follow it in the same frame
    schedule();
  };
  const schedule = () => {
    if (!loops.has(L) || S.hidden || L.id || L.timer) return;
    const wait = L.due - performance.now() - 2;
    if (wait > 1) L.timer = setTimeout(() => { L.timer = 0; L.id = requestAnimationFrame(tick); }, wait);
    else L.id = requestAnimationFrame(tick);
  };
  L.park = () => { clearTimeout(L.timer); cancelAnimationFrame(L.id); L.timer = L.id = 0; };
  L.resume = () => { L.last = L.due = performance.now(); schedule(); };
  const stop = () => { loops.delete(L); L.park(); };
  loops.add(L);
  schedule();
  return stop;
}

// ---------------------------------------------------------------- ctx (the widget API)
function makeCtx(inst) {
  const m = inst.manifest;
  // Cleanup of a live timer or loop. Stopping it (or a ctx.after firing) removes the entry, so the list stays
  // as long as what is actually running, not one entry per timer ever started (WS-22).
  const untrack = (entry) => { const k = inst.disposers.indexOf(entry); if (k >= 0) inst.disposers.splice(k, 1); };
  const track = (stop) => { const entry = () => { untrack(entry); stop(); }; inst.disposers.push(entry); return entry; };
  const on = (name, fn) => {
    if (!inst.listeners.has(name)) inst.listeners.set(name, new Set());
    inst.listeners.get(name).add(fn);
    if (name === 'pointer') updatePointerTracking();
    return () => { inst.listeners.get(name)?.delete(fn); if (name === 'pointer') updatePointerTracking(); };
  };
  const hostCall = (method, params = {}) => call(method, { ...params, widget: m.id });
  // Permission-gated calls (run, fetch) carry this instance's capability key. The server checks the
  // permission against the manifest the key was issued for, never a widget id in the request (WS-1).
  // Each mount has its own number, so a late grant from an earlier mount can't retire this mount's key, and
  // code left over from an earlier mount gets no key at all.
  const mount = inst.mountSeq;
  const privCall = async (method, params) => {
    if (!inst.mounted || inst.mountSeq !== mount) throw new Error(`${m.id}: widget is not mounted`);
    inst.cap ??= call('instance.grant', { instance: inst.id, widget: m.id, mount }).catch((e) => { inst.cap = null; throw e; });
    return call(method, { ...params, widget: m.id, cap: await inst.cap });
  };

  // One overlay host per layer: 'back' sits behind an expanded widget, 'front' above it.
  const rootFor = (layer = 'back') => {
    layer = layer === 'front' ? 'front' : 'back';
    if (!inst.overlayHosts[layer]) {
      const host = document.createElement('div');
      host.style.cssText = 'position:fixed;inset:0;pointer-events:none';
      host.dataset.owner = inst.id;
      host.dataset.layer = layer;
      const sh = host.attachShadow({ mode: 'open' });
      const root = document.createElement('div');
      root.className = 'ws-root';
      root.dataset.theme = S.themePack.id;
      root.style.cssText = 'position:absolute;inset:0;pointer-events:none';
      sh.append(...styleLinks(m), root);
      perf?.observe(sh, inst.id);
      (layer === 'front' ? overlayFront : overlayLayer).append(host);
      inst.overlayHosts[layer] = { host, root };
    }
    return inst.overlayHosts[layer].root;
  };
  const overlay = {
    get root() { return rootFor('back'); },
    rootFor,
    create({ interactive = false, className = '', html = '', layer = 'back', actor = null } = {}) {
      const el = document.createElement('div');
      el.className = className;
      el.style.cssText = `position:absolute;left:0;top:0;pointer-events:${interactive ? 'auto' : 'none'}`;
      el.innerHTML = html;
      el.dataset.layer = layer === 'front' ? 'front' : 'back';
      rootFor(el.dataset.layer).append(el);
      if (interactive) inst.interactive.add(el);
      el.setLayer = (l) => {
        l = l === 'front' ? 'front' : 'back';
        if (el.dataset.layer === l) return;
        el.dataset.layer = l;
        rootFor(l).append(el);
      };
      if (actor) {
        // Actors are characters other widgets can see through ctx.desktop.actors().
        el.dataset.actor = `${inst.id}:${actor.name || actor.role || 'actor'}:${inst.actors.size}`;
        el.actor = { role: actor.role || 'npc', name: actor.name || '', kind: actor.kind || '', state: actor.state || 'idle' };
        inst.actors.add(el);
        el.setActorState = (s = {}) => {
          if (s.layer) el.setLayer(s.layer);
          for (const k of ['state', 'name', 'kind']) if (k in s) el.actor[k] = s[k];
        };
      }
      el.setInteractive = (on) => {
        el.style.pointerEvents = on ? 'auto' : 'none';
        if (on) inst.interactive.add(el); else inst.interactive.delete(el);
        scheduleRegion();
      };
      el.addEventListener('contextmenu', (e) => { e.preventDefault(); frameMenu(inst, e.clientX, e.clientY); });
      return el;
    },
  };

  return {
    id: inst.id,
    widget: m,
    variant: inst.cfg.variant || null,
    root: inst.root,
    shadow: inst.shadow,
    asset: (p) => `/w/${m.id}/${m._version}/${p}`,
    log: (...args) => {
      console.log(`[${m.id}]`, ...args);
      log('info', args.map((a) => (typeof a === 'string' ? a : JSON.stringify(a))).join(' '), `${m.id}:${inst.id}`);
    },
    get settings() { return inst.settings; },
    setSetting: (k, v) => inst.setSettings({ [k]: v }),
    openSettings: () => openSettings(inst),
    storage: storageApi('i-' + inst.id, inst),
    shared: storageApi('w-' + m.id, inst),
    frame: {
      setTitle: (t) => inst.setStyle({ title: t }),
      showTitle: (b) => inst.setStyle({ showTitle: !!b }),
      setStyle: (p) => inst.setStyle(p),
      getStyle: () => ({ ...inst.style }),
      resize: (w, h) => inst.resize(w, h),
      moveTo: (x, y) => inst.moveTo(x, y),
      getRect: () => inst.rect(),
      expand: () => inst.setExpanded(true),
      collapse: () => inst.setExpanded(false),
      toggleExpand: () => inst.toggleExpand(),
      isExpanded: () => !!inst.cfg.expanded,
      close: () => inst.close(),
      setTearable: (on) => { inst.tearable = !!on; },
      protect: (rects) => { inst.protect = (rects || []).map((r) => ({ x: +r.x || 0, y: +r.y || 0, w: +r.w || 0, h: +r.h || 0 })); },
    },
    menu: {
      add(item) {
        inst.menuItems.push(item);
        return () => { inst.menuItems = inst.menuItems.filter((i) => i !== item); };
      },
    },
    on,
    keys: {
      /** Consume these keys (e.g. ['Escape']) while your widget has focus: the host won't act on them. */
      capture(list) { for (const k of list) inst.captured.add(k); return () => { for (const k of list) inst.captured.delete(k); }; },
    },
    every: (ms, fn) => { const t = setInterval(perf ? perf.wrap(inst.id, 'every', fn) : fn, ms); return track(() => clearInterval(t)); },
    after: (ms, fn) => {
      const f = perf ? perf.wrap(inst.id, 'after', fn) : fn;
      const t = setTimeout(() => { untrack(cancel); f(); }, ms);
      const cancel = track(() => clearTimeout(t));
      return cancel;
    },
    raf(fn, { fps = 60 } = {}) {
      if (perf) fn = perf.wrap(inst.id, 'raf', fn);
      return track(animLoop(fn, fps, (e) => reportError(inst, e), inst));
    },
    get theme() { return { ...S.theme }; },
    ui: { micro },
    say: (text, opts) => say(inst, text, opts),
    particles: {
      burst(opts = {}) {
        const r = inst.el.getBoundingClientRect();
        (opts.layer === 'back' ? particlesBack : particles).burst({ x: r.left + r.width / 2, y: r.top + r.height / 2, ...opts });
      },
    },
    overlay,
    toWindow(x, y) { const r = inst.contentEl.getBoundingClientRect(); return { x: r.left + x, y: r.top + y }; },
    fromWindow(x, y) { const r = inst.contentEl.getBoundingClientRect(); return { x: x - r.left, y: y - r.top }; },
    desktop: {
      size: () => ({ w: innerWidth, h: innerHeight }),
      widgets: snapshot,
      sheet: () => tickets.sheetInfo(),
      // Built-in widgets only (e.g. fsck's "widget doctor"): remount another widget instance.
      restart: (id) => {
        if (!m._builtin) throw new Error('ctx.desktop.restart is reserved for built-in widgets');
        const target = S.instances.get(id);
        if (!target || target === inst) return false;
        target.remount();
        return true;
      },
      actors: actorsList,
      // WS-39: act on another widget's creature; its widget gets an `actor-poke` event and decides what happens.
      poke: (actorId, spec) => pokes.poke({ id: inst.id, widget: m.id, inst }, actorId, spec),
      tickets: {
        file: (spec) => tickets.file(inst, spec),
        update: (id, patch) => tickets.update(inst, id, patch),
        claim: (id) => tickets.claim(inst, id),
        progress: (id, p) => tickets.progress(inst, id, p),
        resolve: (id, info) => tickets.resolve(inst, id, info),
        list: (filter) => tickets.list(filter),
      },
    },
    pointer: () => ({ ...S.pointer }),
    send: (target, data) => deliver({ id: inst.id, widget: m.id }, target, data),
    host: {
      notify: (title, body = '') => hostCall('notify', { title, body }),
      stats: () => hostCall('stats'),
      open: (url) => hostCall('open', { url }),
      fetch: (url, opts = {}) => privCall('fetch', { ...opts, url }),
      run: (cmd, opts = {}) => privCall('run', { ...opts, cmd }),
      apps: () => hostCall('apps'),
      desktopItems: () => hostCall('desktopItems'),
      focus: () => { focusInstance(inst); return hostCall('host.focus'); },
    },
  };
}

function deliver(from, target, data) {
  for (const i of S.instances.values()) {
    if (i.id === from.id) continue;
    if (target === '*' || i.id === target || i.manifest.id === target) i.emit('message', { from, data });
  }
}

// ---------------------------------------------------------------- global pointer & keys
function updatePointerTracking() {
  const want = [...S.instances.values()].some((i) => i.mounted && i.listeners.get('pointer')?.size);
  if (want === S.pointerTracking) return;
  S.pointerTracking = want;
  if (HOST !== 'browser') call('host.pointer', { on: want }).catch(() => {});
}
function setPointer(x, y) {
  if (x === S.pointer.x && y === S.pointer.y) return;
  S.pointer = { x, y };
  if (S.pointerTracking) broadcast('pointer', { x, y });
}
window.__wsPointer = setPointer; // called by the desktop host (~30 Hz, works outside the input region)
addEventListener('pointermove', (e) => { setPointer(e.clientX, e.clientY); tickets.notePointer(e.clientX, e.clientY, false); }, true);
addEventListener('pointerdown', (e) => tickets.notePointer(e.clientX, e.clientY, true), true);
addEventListener('keydown', () => tickets.noteKey(), true);

function actorInfo(i, el) {
  // While hidden the layers are out of rendering (no layout): report where the actor was (WS-4).
  if (!document.body.classList.contains('ws-asleep')) {
    const r = el.getBoundingClientRect();
    el.wsRect = { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) };
  }
  return { id: el.dataset.actor, instance: i.id, widget: i.manifest.id, ...el.actor, layer: el.dataset.layer,
    rect: el.wsRect || { x: 0, y: 0, w: 0, h: 0 } };
}
function actorsList() {
  const out = [];
  for (const i of S.instances.values()) for (const el of i.actors) if (el.isConnected) out.push(actorInfo(i, el));
  return out;
}

// ---------------------------------------------------------------- actor pokes (WS-39; rules in lib/pokes.js)
const pokes = createPokes({
  find(id) {
    for (const i of S.instances.values()) {
      if (!i.mounted) continue;
      for (const el of i.actors) if (el.isConnected && el.dataset.actor === id) return { owner: i, el };
    }
    return null;
  },
  hidden: () => S.hidden,
  // On screen: inside the window, and not a back-layer actor covered by the sheet (unless it shows through a tear).
  visible({ owner, el }) {
    const a = actorInfo(owner, el), r = a.rect;
    if (r.w <= 0 || r.h <= 0 || r.x + r.w <= 0 || r.y + r.h <= 0 || r.x >= innerWidth || r.y >= innerHeight) return false;
    const sheet = a.layer === 'back' ? tickets.sheetInfo() : null;
    return !sheet || sheet.tears.some((t) => tickets.inPolygon(r.x + r.w / 2, r.y + r.h / 2, t.points));
  },
  deliver: (owner, payload) => owner.emit('actor-poke', payload),
  fromActor({ inst }) {
    const el = [...inst.actors].find((e) => e.isConnected);
    if (!el) return null;
    const { id, name, role, kind, layer, rect } = actorInfo(inst, el);
    return { id, name, role, kind, layer, rect };
  },
});

function focusInstance(inst) { S.focused = inst?.id ?? null; }

// The widget you last clicked (frame or one of its overlay elements) has keyboard focus.
addEventListener('pointerdown', (e) => {
  for (const n of e.composedPath()) {
    if (n.classList?.contains('ws-frame') && n.dataset.id) { S.focused = n.dataset.id; return; }
    if (n.dataset?.owner) { S.focused = n.dataset.owner; return; }
  }
}, true);

for (const type of ['keydown', 'keyup']) {
  addEventListener(type, (e) => {
    const inst = S.instances.get(S.focused);
    if (!inst) return;
    const t = e.composedPath()[0];
    const inInput = !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
    inst.emit('key', { key: e.key, code: e.code, type, repeat: e.repeat, inInput, ctrl: e.ctrlKey, shift: e.shiftKey, alt: e.altKey });
  }, true);
}

// ---------------------------------------------------------------- speech bubbles
const liveBubbles = new Set();   // {place} of every open bubble
function say(inst, text, opts = {}) {
  // Up to 3 bubbles per widget at once, one per channel (e.g. the stickman and an app talking).
  const channel = String(opts.channel || 'main');
  inst.bubbles.get(channel)?.close();
  if (inst.bubbles.size >= 3) [...inst.bubbles.values()][0].close();
  const anchor = opts.anchor;
  // A bubble lives in its speaker's layer, so a creature hidden behind a sheet can't talk over it.
  const layer = opts.layer || (anchor instanceof Element
    ? anchor.closest?.('[data-layer]')?.dataset.layer || anchor.getRootNode().host?.dataset.layer : null) || 'front';
  const el = document.createElement('div');
  el.className = 'ws-bubble';
  (layer === 'back' ? bubbleBack : bubbleLayer).append(el);
  let alive = true, full = String(text), shown = opts.typing ? 0 : full.length, typeStart = performance.now(), timer = 0;
  // Follows its anchor in the same frame as the speaker's ctx.raf loop (animLoop calls place), plus a
  // light timer for typing and for anchors that move without a loop (a dragged frame). Never per vsync.
  const place = () => {
    if (!alive || S.hidden) return;
    if (shown < full.length) {          // typing: about 40 characters a second
      const n = Math.min(full.length, Math.ceil((performance.now() - typeStart) * 0.04));
      if (n !== shown) { shown = n; el.textContent = full.slice(0, n); }
    }
    let x, y, under;
    if (anchor instanceof Element) { const r = anchor.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top - 10; under = r.bottom + 10; }
    else if (anchor && 'x' in anchor) { x = anchor.x; y = anchor.y; under = y + 20; }
    else { const r = inst.el.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top - 10; under = r.bottom + 10; }
    const bw = el.offsetWidth / 2 + 6;
    // No room above the speaker (top edge): hang below it rather than over it (WS-2).
    const below = y < el.offsetHeight + 6;
    const left = Math.round(clamp(x, bw, innerWidth - bw)) + 'px';
    const top = Math.round(below ? Math.min(under, innerHeight - el.offsetHeight - 6) : y) + 'px';
    if (el.style.left !== left) el.style.left = left; // unchanged writes still cost a repaint
    if (el.style.top !== top) el.style.top = top;
    if (el.classList.contains('below') !== below) el.classList.toggle('below', below);
  };
  const pump = () => { place(); timer = setTimeout(pump, S.hidden ? 500 : shown < full.length ? 33 : 100); };
  el.textContent = opts.typing ? '' : full;
  pump();
  const follower = { place, inst };
  liveBubbles.add(follower);
  const handle = {
    update(t) { full = String(t); shown = opts.typing ? 0 : full.length; typeStart = performance.now(); el.textContent = full.slice(0, shown); },
    close() {
      if (!alive) return;
      alive = false;
      clearTimeout(timer);
      liveBubbles.delete(follower);
      el.classList.add('out');
      setTimeout(() => el.remove(), 260);
      if (inst.bubbles.get(channel) === handle) inst.bubbles.delete(channel);
    },
  };
  const duration = opts.duration ?? 2200 + 55 * full.length;
  if (duration > 0) setTimeout(handle.close, duration);
  inst.bubbles.set(channel, handle);
  return handle;
}

// ---------------------------------------------------------------- menus & dialogs
function openSettings(inst) {
  const fields = inst.manifest.settings || [];
  if (!fields.length) return;
  ui.settingsDialog(`${inst.manifest.name} settings`, fields, inst.settings, (v) => inst.setSettings(v));
}

function frameMenu(inst, x, y) {
  const s = inst.style, m = inst.manifest;
  inst.el.classList.add('ws-menu-open');
  ui.menu(x, y, [
    ...inst.menuItems.map((it) => ({ ...it, action: () => it.action?.() })),
    inst.menuItems.length ? 'sep' : null,
    m.expandable ? { icon: inst.cfg.expanded ? '⤡' : '⤢', label: inst.cfg.expanded ? 'Exit full screen' : 'Expand to full screen', action: () => inst.toggleExpand() } : null,
    m.settings?.length ? { icon: '⚙', label: 'Settings…', action: () => openSettings(inst) } : null,
    { kind: 'label', label: 'Look' },
    // A theme lists the looks that differ in it (Night Cron's glass is already nearly opaque, so Solid looked the
    // same, WS-18); the instance's current look always stays visible.
    { kind: 'seg', value: s.look, onChange: (v) => inst.setStyle({ look: v }),
      options: [{ label: 'Glass', value: 'glass' }, { label: 'Tint', value: 'tint' }, { label: 'Solid', value: 'solid' }, { label: 'Clear', value: 'clear' }]
        .filter((o) => !S.themePack.looks || S.themePack.looks.includes(o.value) || o.value === s.look) },
    { kind: 'seg', value: `${!!s.showTitle}|${!!s.border}`, onChange: (v) => inst.setStyle({ showTitle: v[0] === 't', border: v.endsWith('true') }),
      options: [{ label: 'Title', value: `${!s.showTitle}|${!!s.border}` }, { label: 'Border', value: `${!!s.showTitle}|${!s.border}` }]
        .map((o, i) => ({ ...o, label: (i === 0 ? s.showTitle : s.border) ? `✓ ${o.label}` : o.label })) },
    'sep',
    m.multiInstance ? { icon: '⧉', label: 'Duplicate', action: () => addInstance(m.id, { variant: inst.cfg.variant, settings: inst.cfg.settings, style: inst.cfg.style }) } : null,
    { icon: '↻', label: 'Reload widget', action: () => inst.remount() },
    { icon: '✎', label: 'Edit widgets', action: () => setEdit(true) },
    S.config.solo ? null : { icon: '＋', label: 'Add widget…', action: openGallery },
    'sep',
    S.config.solo ? null : { icon: '✕', label: 'Remove', danger: true, action: () => inst.close() },
  ], { onClose: () => inst.el.classList.remove('ws-menu-open') });
  scheduleRegion();
}

function launcherMenu(e, el) {
  ui.menu(0, 0, [
    { icon: '＋', label: 'Add widget…', action: openGallery },
    { icon: '⬢', label: 'Navigator…', action: showNavigator },
    { icon: '✎', label: S.edit ? 'Finish editing' : 'Edit widgets', action: () => setEdit(!S.edit) },
    { icon: S.hidden ? '◉' : '◌', label: S.hidden ? 'Show widgets' : 'Hide widgets', action: toggleHidden },
    { icon: S.config.tears !== false ? '☑' : '☐', label: 'Characters may tear full-screen widgets', keepOpen: true, action: () => {
      S.config.tears = S.config.tears === false;
      call('config.set', { key: 'tears', value: S.config.tears });
      return { icon: S.config.tears ? '☑' : '☐' };   // the menu stays open, so the change is visible (WS-18)
    } },
    { kind: 'label', label: 'Theme' },
    { kind: 'seg', value: S.themePack.id, onChange: (id) => call('theme.set', { id }),
      options: S.themes.map((t) => ({ label: t.name, value: t.id })) },
    { icon: '?', label: 'Help & shortcuts', action: () => { ui.helpDialog(); scheduleRegion(); } },
    { icon: '↻', label: 'Reload all', action: () => location.reload() },
  ], { anchor: el.getBoundingClientRect() });
  scheduleRegion();
}

// The ✦ Widgets panel shows how many copies of each widget (per variant) are on the desktop, with + and ×; × removes
// the newest copy and asks first when that copy has saved data (WS-25). Map order is the order copies were added.
const copiesOf = (w, variant) => [...S.instances.values()].filter((i) => i.cfg.widget === w.id
  && (variant ? i.cfg.variant === variant : !w.variants?.length || !i.cfg.variant));
const newestCopy = (w, variant) => copiesOf(w, variant).at(-1);
function openGallery() {
  ui.gallery([...S.widgets.values()], (w, variant) => addInstance(w.id, { variant }), {
    onClose: scheduleRegion,
    count: (w, variant) => copiesOf(w, variant).length,
    remove: (w, variant) => newestCopy(w, variant)?.close(),
    hasData: (w, variant) => { const i = newestCopy(w, variant); return !!i && Object.keys(stores.get('i-' + i.id)?.data || {}).length > 0; },
  });
  scheduleRegion();
}

// Navigator (shell/lib/navigator.js): browse, install, update and remove widgets.
function showNavigator() {
  openNavigator({ widgets: () => S.widgets, addInstance, onClose: scheduleRegion });
  scheduleRegion();
}

function setEdit(on) {
  S.edit = on;
  document.body.classList.toggle('ws-edit', on);
  ui.toolbar(on, { onAdd: openGallery, onDone: () => setEdit(false) });
  broadcast('editmode', { on });
  scheduleRegion();
}

let asleepTimer = 0;
function toggleHidden() {
  S.hidden = !S.hidden;
  for (const L of loops) S.hidden ? L.park() : L.resume();
  // After the fade-out the hidden layers leave rendering (content-visibility, ws-asleep): any DOM write under
  // `visibility: hidden` still costs a full-layer paint (a blink, a bubble, a stats refresh; WS-4, WS-23).
  clearTimeout(asleepTimer);
  if (S.hidden) asleepTimer = setTimeout(() => { actorsList(); document.body.classList.add('ws-asleep'); }, 300);
  else if (document.body.classList.contains('ws-asleep')) {
    // Back into rendering at opacity 0 first, so taking ws-hidden off below fades in instead of popping (WS-27).
    document.body.classList.remove('ws-asleep');
    getComputedStyle(desk).opacity;   // style flush
  }
  document.body.classList.toggle('ws-hidden', S.hidden);
  broadcast('visibility', { visible: !S.hidden });
  scheduleRegion();
}

addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || e.defaultPrevented) return;          // a menu/dialog already handled it
  const focused = S.instances.get(S.focused);
  if (focused?.captured.has('Escape')) return;                    // the widget consumes Esc itself
  const expanded = [...S.instances.values()].find((i) => i.cfg.expanded);
  if (expanded) expanded.setExpanded(false);
  else if (S.edit) setEdit(false);
});

// Always-visible way out of full screen, even for widgets that hide the host controls.
let exitPill = null;
function updateExitPill() {
  const expanded = [...S.instances.values()].find((i) => i.cfg.expanded);
  if (!expanded) { exitPill?.remove(); exitPill = null; return; }
  if (!exitPill) {
    exitPill = ui.h('button', { class: 'ws-exit-pill', title: 'Exit full screen (Esc)' }, '⤡ Exit full screen', ui.h('kbd', {}, 'Esc'));
    document.getElementById('ws-ui').append(exitPill);
  }
  exitPill.onclick = () => [...S.instances.values()].find((i) => i.cfg.expanded)?.setExpanded(false);
}

// ---------------------------------------------------------------- instances
// After a monitor or resolution change, frames saved off the current screen come back within reach (WS-6).
function fitAll() {
  // Until the window has the size the host reports, innerWidth/innerHeight are a temporary size: fitting then
  // would pull frames in and push them back a moment later. The resize event brings the real size.
  const hs = S.host?.size;
  if (hs && (Math.abs(innerWidth - hs.w) > 2 || Math.abs(innerHeight - hs.h) > 2)) return;
  let moved = false;
  for (const i of S.instances.values()) {
    if (i.fitOnScreen()) { moved = true; i.emit('move', { x: i.cfg.x, y: i.cfg.y }); }
    i.applyRect();
  }
  if (moved) saveLayout();
}

function freeSpot(w, h) {
  const taken = [...S.instances.values()].map((i) => i.rect());
  const hit = (x, y) => taken.some((r) => x < r.x + r.w + 12 && x + w + 12 > r.x && y < r.y + r.h + 12 && y + h + 12 > r.y);
  for (let y = 24; y + h < innerHeight; y += 24)
    for (let x = innerWidth - w - 24; x > 0; x -= 24) if (!hit(x, y)) return { x, y };
  return { x: (innerWidth - w) / 2, y: (innerHeight - h) / 2 };
}

async function addInstance(widgetId, extra = {}) {
  if (widgetId.includes(':')) [widgetId, extra.variant] = widgetId.split(':'); // "widget:variant"
  const m = S.widgets.get(widgetId);
  if (!m) return null;
  if (!m.multiInstance) {
    const existing = [...S.instances.values()].find((i) => i.manifest.id === widgetId);
    if (existing) { existing.el.animate([{ transform: 'scale(1.04)' }, { transform: 'none' }], 300); return existing; }
  }
  const variant = (m.variants || []).find((v) => v.id === extra.variant) || null;
  const { w, h } = variant?.size || m.size;
  const pos = extra.x != null ? { x: extra.x, y: extra.y } : freeSpot(w, h);
  const cfg = { id: uid(widgetId), widget: widgetId, ...(variant ? { variant: variant.id } : {}), ...pos, w, h,
    style: extra.style || {}, settings: extra.settings || {}, expanded: false };
  const inst = new Instance(cfg);
  S.instances.set(cfg.id, inst);
  saveLayout();
  await inst.mount();
  return inst;
}

function defaultLayout() {
  const W = innerWidth;
  if (S.config.solo) {   // standalone: one instance per variant, side by side from the top right
    const m = S.widgets.get(S.config.soloWidget);
    if (!m) return [];
    const vs = S.config.soloVariants?.length ? S.config.soloVariants : [null];
    let x = W - 24;
    return vs.map((v) => {
      const size = (m.variants || []).find((e) => e.id === v)?.size || m.size;
      x -= size.w + 16;
      return { widget: v ? `${m.id}:${v}` : m.id, x: Math.max(16, x + 16), y: 24 };
    });
  }
  const pick = (id, x, y) => (S.widgets.has(id) ? { widget: id, x, y } : null);
  return [
    pick('clock', W - 324, 24),
    pick('sysmon', W - 324 - 236, 24),
    pick('pet', 60, innerHeight - 250),
  ].filter(Boolean);
}

// ---------------------------------------------------------------- input region (click-through)
let regionTimer = 0, lastRegion = '';
function scheduleRegion() { clearTimeout(regionTimer); regionTimer = setTimeout(updateRegion, 16); }
const snappedRows = new WeakMap();   // interactive overlay -> its last [top, bottom] grid rows (updateRegion)
function updateRegion() {
  if (HOST === 'browser') return;
  const anyExpanded = [...S.instances.values()].some((i) => i.cfg.expanded);
  let payload;
  if (S.edit || ui.isModalOpen() || anyExpanded) payload = { full: true };
  else {
    const rects = [];
    const add = (r, pad = 0) => { if (r.width && r.height) rects.push([r.left - pad, r.top - pad, r.width + 2 * pad, r.height + 2 * pad].map(Math.round)); };
    // Interactive overlays move (creatures): pad them and snap outward to a grid, so the region only
    // changes when one crosses a cell, not on every frame it moves (WS-19). 16 px + a 5 px pad keeps the
    // click-blocking band around a creature at 5–20 px (32 px blocked up to ~42 px of desktop, WS-28).
    const G = 16;
    const addSnapped = (el, pad) => {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const x = Math.floor((r.left - pad) / G) * G, x1 = Math.ceil((r.right + pad) / G) * G;
      let y = Math.floor((r.top - pad) / G) * G, y1 = Math.ceil((r.bottom + pad) / G) * G;
      // Rows keep a little slack: a creature bobbing in place (Mochi's 3 px waddle) used to flip the rows on every
      // step where its padded edge sat next to a grid line, ~8 region updates/s. The previous rows stay while the
      // element is still inside them with at least 1 px of its pad, the rows are at most one step from the fresh
      // ones, and the band they leave is at most pad + G + 3 px (the bob), so a creature that moved down or an
      // overlay that shrank doesn't keep a tall region (WS-28).
      const prev = snappedRows.get(el), slack = pad - 1, cap = pad + G + 3;
      if (prev && r.top - pad + slack >= prev[0] && r.bottom + pad - slack <= prev[1]
        && Math.abs(y - prev[0]) <= G && Math.abs(y1 - prev[1]) <= G
        && r.top - prev[0] <= cap && prev[1] - r.bottom <= cap) [y, y1] = prev;
      snappedRows.set(el, [y, y1]);
      rects.push([x, y, x1 - x, y1 - y]);
    };
    if (!S.hidden) {
      for (const i of S.instances.values()) {
        add(i.el.getBoundingClientRect(), 6);
        for (const el of i.interactive) if (el.isConnected) addSnapped(el, 5);
      }
    }
    for (const el of document.getElementById('ws-ui').children) add(el.getBoundingClientRect());
    payload = { rects };
  }
  const key = JSON.stringify(payload);
  if (key !== lastRegion) {
    lastRegion = key;
    call('host.inputRegion', payload).catch(() => {});
  }
}
ui.onModalChange(scheduleRegion);
// Keeps up with moving interactive overlays (creatures). Without any, a once-a-second check is a safety net.
let regionTicks = 0;
setInterval(() => {
  if (HOST === 'browser') return;
  if (++regionTicks % 8 === 0 || (!S.hidden && [...S.instances.values()].some((i) => i.interactive.size))) updateRegion();
}, 120);

// ---------------------------------------------------------------- errors
function reportError(inst, e) {
  console.error(e);
  log('error', e?.stack || String(e), inst ? `${inst.manifest.id}:${inst.id}` : 'shell');
}
addEventListener('error', (e) => {
  const wid = (e.filename?.match(/\/w\/([^/]+)\//) || [, 'shell'])[1];
  log('error', `${e.message} @ ${e.filename}:${e.lineno}`, wid);
  const inst = [...S.instances.values()].find((i) => i.manifest.id === wid);
  if (inst) fileErrorTicket(inst, e.message);
});

// A widget that crashes files an 'error' ticket (deduped for 10 min) so a repair daemon can react.
const HOST_FILER = { id: 'host', manifest: { id: 'host' }, shadow: null };
const errorSeen = new Map();
function fileErrorTicket(inst, err) {
  const msg = String(err?.message || err).split('\n')[0];
  const key = `${inst.id}|${msg}`;
  if (Date.now() - (errorSeen.get(key) || 0) < 600000) return;
  errorSeen.set(key, Date.now());
  const r = inst.rect();
  tickets.file(HOST_FILER, { kind: 'error', sev: 2, x: r.x + r.w - 20, y: r.y + 10, ttl: 600000,
    label: `${inst.manifest.id}: ${msg}`.slice(0, 60), target: inst.id });
}
addEventListener('unhandledrejection', (e) => log('error', e.reason?.stack || String(e.reason), (String(e.reason?.stack).match(/\/w\/([^/]+)\//) || [, 'shell'])[1]));

// ---------------------------------------------------------------- theme & glass
function updateDark() {
  const pref = S.themePack.dark;
  const dark = pref === true ? true : pref === false ? false : S.systemDark;
  const changed = dark !== S.theme.dark || S.theme.name !== S.themePack.id;
  S.theme = { dark, name: S.themePack.id };
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  return changed;
}

async function loadThemeFonts(pack) {
  window.__wsFonts ??= new Set();
  await Promise.all((pack.fonts || []).map((f) => {
    const key = `${f.family}|${f.weight}`;
    if (window.__wsFonts.has(key)) return null;
    window.__wsFonts.add(key);
    const face = new FontFace(f.family, `url("/themes/${pack.id}/${f.file}")`, { weight: f.weight || '400' });
    document.fonts.add(face);
    return face.load().catch((e) => reportError(null, e));
  }));
}

// Theme packs: themes/<id>/theme.css for the page, theme fonts, and an optional kit for widgets.
async function applyThemePack(id) {
  const pack = S.themes.find((t) => t.id === id) || S.themes.find((t) => t.id === 'glass') || { id: 'glass', frame: {} };
  S.themePack = pack;
  let link = document.getElementById('ws-theme');
  if (!link) { link = Object.assign(document.createElement('link'), { id: 'ws-theme', rel: 'stylesheet' }); document.head.append(link); }
  const loaded = new Promise((res) => { link.onload = res; link.onerror = res; setTimeout(res, 1500); });
  link.href = `/themes/${pack.id}/theme.css`;
  document.documentElement.dataset.wsTheme = pack.id;
  await Promise.all([loaded, loadThemeFonts(pack)]);
  const changed = updateDark();
  for (const i of S.instances.values()) { i.applyThemeKit(); i.applyEdge(); }
  if (changed) broadcast('theme', { ...S.theme });
}

async function applyTheme(t) {
  S.systemDark = !!t.dark;
  if (updateDark()) broadcast('theme', { ...S.theme });
  if (t.wallpaper) {
    document.body.style.setProperty('--ws-wallpaper', `url("${t.wallpaper}")`);
    try {
      S.glassUrl = (await blurredWallpaper(t.wallpaper, S.config.glassBlur || 28)).url;
    } catch (e) { S.glassUrl = null; reportError(null, e); }
  } else S.glassUrl = null;
  for (const i of S.instances.values()) i.applyGlass();
}

// ---------------------------------------------------------------- events from the core
function onEvent(type, data) {
  switch (type) {
    case 'theme': applyTheme(data); break;
    case 'theme-pack': applyThemePack(data.id); break;
    case 'host':
      S.host = data;
      fitAll();
      break;
    case 'widgets':
      S.widgets = new Map(data.map((w) => [w.id, w]));
      for (const i of S.instances.values()) if (i.manifest.missing && S.widgets.has(i.cfg.widget)) i.remount();
      refreshNavigator();
      break;
    case 'widget-removed': // uninstalled through the Navigator: close its instances
      for (const i of [...S.instances.values()]) if (i.cfg.widget === data.id) i.close();
      break;
    case 'widget-changed':
      S.widgets.set(data.id, data);
      for (const i of S.instances.values()) if (i.manifest.id === data.id) i.remount();
      break;
    case 'command': onCommand(data); break;
  }
}

function onCommand(c) {
  switch (c.cmd) {
    case 'edit': setEdit(c.on ?? !S.edit); break;
    case 'gallery': openGallery(); break;
    case 'navigator': showNavigator(); break;
    case 'toggle': toggleHidden(); break;
    case 'reload': location.reload(); break;
    case 'add': addInstance(c.widget, { settings: c.settings }); break;
    case 'remove': S.instances.get(c.id)?.close(); break;
    case 'send': deliver({ id: 'widgetctl', widget: 'widgetctl' }, c.target, c.data); break;
  }
}

// ---------------------------------------------------------------- boot
async function boot() {
  const st = await call('state');
  S.config = st.config || {};
  S.host = st.host;
  S.widgets = new Map(st.widgets.map((w) => [w.id, w]));
  S.themes = st.themes || [];
  await applyThemePack(S.config.theme || 'night-cron');
  await applyTheme(st.theme);
  if (S.config.launcher !== false) {
    const btn = ui.launcher(S.config.launcherCorner, launcherMenu);
    // First run: point at the menu once (remembered per browser profile; harmless if storage is blocked).
    let seen = false;
    try { seen = localStorage.getItem('ws-tip-launcher') === '1'; } catch { /* storage unavailable */ }
    if (!seen) setTimeout(() => { ui.tip(btn, 'Your widgets menu lives here: add widgets, the Navigator, themes, edit layout and help. Right-click any widget for its own menu.', () => { try { localStorage.setItem('ws-tip-launcher', '1'); } catch { /* ignore */ } scheduleRegion(); }); scheduleRegion(); }, 1500);
  }

  let cfgs = st.layout?.instances;
  // Solo mode has no launcher to add the widget back, so an empty layout means "start fresh" there (WS-15).
  if (!cfgs || (S.config.solo && !cfgs.length)) {
    for (const d of defaultLayout()) await addInstance(d.widget, { x: d.x, y: d.y });
  } else {
    for (const cfg of cfgs) {
      if (!S.widgets.has(cfg.widget)) log('warn', `widget ${cfg.widget} not found; instance ${cfg.id} kept as a placeholder`);
      const inst = new Instance({ ...cfg, expanded: false });
      S.instances.set(cfg.id, inst);
    }
    fitAll();   // before mounting: widgets start at their reachable spot (Mochi at its nest, WS-6)
    await Promise.all([...S.instances.values()].map((i) => i.mount()));
  }
  fitAll();
  listen(onEvent);
  saveLayout();
  addEventListener('resize', () => { fitAll(); scheduleRegion(); });
}

boot().catch((e) => { reportError(null, e); document.body.textContent = 'WidgetSystem failed to start: ' + e; });
