// Opt-in performance counters for tools/perf. Loaded only when the shell URL has ?perf
// (runtime.js imports this module lazily), so a normal shell never pays for it.
//
// Per owner (a widget instance id, or 'shell:*' for the host's own layers) it counts:
//   raf / every / after   widget callbacks run through ctx.raf / ctx.every / ctx.after
//   mut                   DOM mutation records (MutationObserver) in its shadow roots, overlays and frame
//   paints                canvas paints: bursts of 2D draw calls on one canvas within one task
//   paintPx               canvas pixels behind those paints (canvas width × height per paint)
// plus page-wide animation frames (distinct requestAnimationFrame timestamps) and pointer positions the
// desktop host pushed in (the real mouse moving drives these, so they show user activity during a run).
//
// Read with `widgetctl eval '__wsPerf.read()'`; counters only grow, so take deltas.
export function createPerf() {
  const owners = new Map();
  const get = (id) => {
    let c = owners.get(id);
    if (!c) owners.set(id, (c = { raf: 0, every: 0, after: 0, mut: 0, paints: 0, paintPx: 0 }));
    return c;
  };
  const page = { frames: 0, rafCallbacks: 0, pointer: 0 };

  // ---- widget callbacks (runtime.js wraps ctx.raf / every / after with this, only when perf is on)
  const wrap = (id, kind, fn) => {
    const c = get(id);
    return function wsPerfCounted(...args) { c[kind]++; return fn.apply(this, args); };
  };

  // ---- DOM mutations: one observer per shadow root (frames' content and overlay layers)
  const observe = (root, id) => {
    const c = get(id);
    new MutationObserver((recs) => { c.mut += recs.length; })
      .observe(root, { subtree: true, childList: true, attributes: true, characterData: true });
  };
  // The light DOM (frames, bubbles, rims, UI) is attributed by the nearest frame or top-level layer.
  const lightOwner = (node) => {
    const el = node.nodeType === 1 ? node : node.parentElement;
    const frame = el?.closest?.('.ws-frame[data-id]');
    if (frame) return frame.dataset.id;
    let top = el;
    while (top && top.parentElement && top.parentElement !== document.body) top = top.parentElement;
    return 'shell:' + (top?.id || top?.tagName?.toLowerCase() || 'page').replace(/^ws-/, '');
  };
  new MutationObserver((recs) => { for (const r of recs) get(lightOwner(r.target)).mut++; })
    .observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });

  // ---- canvas paints: the first draw call on a canvas in a task counts one paint
  const canvasOwner = new WeakMap();
  const ownerOf = (cv) => {
    let id = canvasOwner.get(cv);
    if (id) return id;
    const host = cv.getRootNode()?.host;
    id = host ? host.dataset?.owner || host.closest?.('.ws-frame[data-id]')?.dataset.id || 'shell:canvas'
      : 'shell:' + (cv.id || 'canvas').replace(/^ws-/, '');
    if (cv.isConnected) canvasOwner.set(cv, id);
    return id;
  };
  let dirty = [];
  const flush = () => { for (const cv of dirty) cv.__wsPerfDirty = false; dirty = []; };
  const P = CanvasRenderingContext2D.prototype;
  for (const name of ['clearRect', 'fillRect', 'strokeRect', 'fill', 'stroke', 'drawImage', 'fillText', 'strokeText', 'putImageData']) {
    const orig = P[name];
    P[name] = function (...args) {
      const cv = this.canvas;
      if (cv && !cv.__wsPerfDirty) {
        cv.__wsPerfDirty = true;
        if (!dirty.length) queueMicrotask(flush);
        dirty.push(cv);
        const c = get(ownerOf(cv));
        c.paints++;
        c.paintPx += cv.width * cv.height;
      }
      return orig.apply(this, args);
    };
  }

  // ---- page animation frames. freeze(true) holds every rAF callback until freeze(false): the harness's
  // reference phase B (widgets hidden) then really does nothing, even if a hidden loop would keep spinning.
  const raf = window.requestAnimationFrame.bind(window), caf = window.cancelAnimationFrame.bind(window);
  let lastT = -1, frozen = false, held = new Map(), heldId = 0;
  const run = (cb) => (t) => {
    page.rafCallbacks++;
    if (t !== lastT) { lastT = t; page.frames++; }
    cb(t);
  };
  window.requestAnimationFrame = (cb) => {
    if (!frozen) return raf(run(cb));
    held.set(--heldId, cb);
    return heldId;
  };
  window.cancelAnimationFrame = (id) => (id < 0 ? held.delete(id) : caf(id));
  const freeze = (on) => {
    frozen = !!on;
    if (!frozen) { const cbs = [...held.values()]; held = new Map(); for (const cb of cbs) raf(run(cb)); }
    return frozen;
  };

  // ---- pointer positions from the host (runtime.js assigns window.__wsPointer after this runs)
  let pointerFn;
  Object.defineProperty(window, '__wsPointer', {
    configurable: true,
    get: () => pointerFn,
    set: (fn) => { pointerFn = (x, y) => { page.pointer++; fn(x, y); }; },
  });

  const api = {
    wrap, observe, freeze,
    read: () => ({ t: performance.now(), page: { ...page }, owners: Object.fromEntries([...owners].map(([k, v]) => [k, { ...v }])) }),
  };
  window.__wsPerf = api;
  return api;
}
