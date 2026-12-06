// fsck: the system's repair daemon. It sleeps on its dock (this widget), wakes on a cron schedule
// or when a ticket is filed, and fixes what other widgets break: torn full-screen panels, cracks
// left after fights, lost objects, crashed widgets. Between jobs it patrols, checks system health
// and widget alignment. Everything it touches is cosmetic: it works on /dev/desk, never on files.
import { W, H, drawFsck } from './src/sprite.js';
import { line } from './src/lines.js';

const G = 1500;
const ABORT = Symbol('abort');
const PERIOD = { rare: 45 * 60e3, normal: 15 * 60e3, busy: 5 * 60e3 };
const PRIORITY = { tear: 0, error: 1, crack: 2, orphan: 3 };
const dayKey = (d = new Date()) => d.toLocaleDateString('sv');
const bbox = (pts) => {
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  return { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) };
};
const inPoly = (x, y, pts) => {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i], [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};

export function mount(ctx) {
  let alive = true;
  const T = ctx.desktop.tickets;

  // ---------------------------------------------------------------- persistent stats (one fsck)
  const stats = Object.assign({ fixed: {}, lost: [], log: [], lastReport: '', lastExit: 0, emptyPatrols: 0, errors: 0 }, ctx.shared.get('stats', {}));
  const save = () => ctx.shared.set('stats', stats);
  const logLine = (msg) => { stats.log.push({ t: Date.now(), msg }); stats.log = stats.log.slice(-30); save(); };

  // ---------------------------------------------------------------- dock (the widget itself)
  ctx.root.innerHTML = `<div class="dock">
    <div class="row status"><i class="led"></i><span class="st"></span></div>
    <div class="row"><span>NEXT RUN</span><b class="next"></b></div>
    <div class="row"><span>LAST EXIT</span><b class="exit"></b></div>
    <div class="row"><span>FIXED TODAY</span><b class="fixed"></b></div>
    <div class="row link" title="Show lost+found"><span>LOST+FOUND</span><b class="lost"></b></div>
    <div class="row"><span>OPEN TICKETS</span><b class="open"></b></div>
    <div class="foot">cosmetic · touches no files</div>
  </div>`;
  const $ = (s) => ctx.root.querySelector(s);
  $('.link').onclick = () => say(stats.lost.length ? 'lost+found: ' + stats.lost.slice(0, 4).map((l) => l.label).join(', ') : 'lost+found is empty. Suspicious.', { force: true, duration: 5000 });

  // ---------------------------------------------------------------- sprite
  const el = ctx.overlay.create({ interactive: true, className: 'fsck', actor: { role: 'repair', name: 'fsck', kind: 'daemon' } });
  const SPRING = 26;   // css px: the coil fully drawn (style.css .spring height)
  el.innerHTML = `<canvas></canvas><svg class="spring" viewBox="0 0 22 ${SPRING}" preserveAspectRatio="none" style="display:none">
    <path d="M11 0 L3 3 L19 7 L3 11 L19 15 L3 19 L19 23 L11 ${SPRING}"/><rect class="cap" x="2" y="${SPRING - 2}" width="18" height="2" rx="1"/></svg>`;
  const cv = el.querySelector('canvas'), spring = el.querySelector('.spring');
  const dpr = Math.min(2, devicePixelRatio || 1);
  cv.width = W * dpr; cv.height = (H + 4) * dpr;
  cv.style.width = W + 'px'; cv.style.height = H + 4 + 'px';
  const g = cv.getContext('2d');
  g.scale(dpr, dpr);

  const look = { face: 'sleep', led: 'blue', stat: 'S', arm: 'down', wheel: 0, progress: 0, squish: 1, pad: false, flip: false, ice: false };
  let drawnKey = '';
  const skin = () => (ctx.settings.look === 'auto' ? (ctx.theme.name === 'night-cron' ? 'neon' : 'classic') : ctx.settings.look);
  function draw() {
    const s = { ...look, skin: skin() };
    const key = JSON.stringify(s);
    if (key !== drawnKey) { drawnKey = key; drawFsck(g, s); }
  }
  const setLook = (p) => { Object.assign(look, p); draw(); };

  // ---------------------------------------------------------------- position & physics
  // me.lift: how far the spring holds the body above the feet (WS-40). pose: squash/stretch and lean of the canvas
  // (a CSS transform, so a stretch is never clipped by the canvas). Both written only when they change.
  const me = { x: 0, y: 0, vx: 0, vy: 0, air: false, layer: 'back', target: null, lift: 0, jx: 0, script: null };
  const pose = { sx: 1, sy: 1, rot: 0 };
  let placed = '', posed = '', springShown = 0;
  function place() {
    const t = `translate(${Math.round(me.x + me.jx - W / 2)}px, ${Math.round(me.y - H - me.lift)}px)`;
    if (t !== placed) { el.style.transform = t; placed = t; }
    const p = pose.sx === 1 && pose.sy === 1 && !pose.rot ? '' : `rotate(${pose.rot.toFixed(1)}deg) scale(${pose.sx.toFixed(2)}, ${pose.sy.toFixed(2)})`;
    if (p !== posed) { cv.style.transform = p; posed = p; }
    const L = Math.round(me.lift);
    if (L !== springShown) {
      springShown = L;
      spring.style.display = L > 0 ? '' : 'none';
      if (L > 0) spring.style.transform = `scaleY(${(L / SPRING).toFixed(2)})`;
    }
  }
  const setPose = (sy, rot = 0) => { pose.sy = sy; pose.sx = sy === 1 ? 1 : 1 / Math.sqrt(sy); pose.rot = rot; };   // volume kept
  const clampX = (x) => Math.max(W / 2, Math.min(ctx.desktop.size().w - W / 2, x));
  function surfaces(layer) {
    const sheet = ctx.desktop.sheet();
    if (layer === 'front' && sheet) return sheet.tears.filter((t) => t.ledge?.w > 24).map((t) => t.ledge);
    return ctx.desktop.widgets().filter((w) => !w.expanded).map((w) => ({ x: w.rect.x, y: w.rect.y, w: w.rect.w }));
  }
  function supportY(x, y, layer) {
    let best = ctx.desktop.size().h - 2;
    for (const p of surfaces(layer)) if (x > p.x + 6 && x < p.x + p.w - 6 && p.y >= y - 3 && p.y < best) best = p.y;
    return best;
  }
  // The surface at x nearest to height y (a place to bounce off on the way).
  function surfaceNear(x, y, layer) {
    let best = ctx.desktop.size().h - 2;
    for (const p of surfaces(layer)) if (x > p.x + 6 && x < p.x + p.w - 6 && Math.abs(p.y - y) < Math.abs(best - y) && p.y > H + 40) best = p.y;
    return best;
  }
  const onOneSurface = (x1, x2, y, layer) => Math.abs(y - (ctx.desktop.size().h - 2)) < 3
    || surfaces(layer).some((p) => Math.abs(p.y - y) < 3 && Math.min(x1, x2) > p.x + 6 && Math.max(x1, x2) < p.x + p.w - 6);

  let lowPower = false, mochiNear = false;
  let urgent = false, hidden = false;
  const speed = () => 70 * (lowPower ? 0.5 : 1) * (mochiNear ? 0.6 : 1) * (urgent ? 2 : 1);

  // The animation loop runs only while fsck rolls, hops or falls.
  let stopLoop = null, pending = null, carried = false;
  const loopOn = () => { if (!stopLoop) stopLoop = ctx.raf(step, { fps: 30 }); };
  function step(dt) {
    if (carried) return;
    if (frozen) { stopLoop?.(); stopLoop = null; return; }   // thaw() restarts it
    if (me.script) {
      runScript(dt);
    } else if (me.air) {
      me.vy += G * dt;
      const py = me.y;
      me.y += me.vy * dt;
      me.x = clampX(me.x + me.vx * dt);
      const s = supportY(me.x, py, me.layer);
      if (me.vy > 0 && me.y >= s) { const v = me.vy; me.y = s; me.vy = me.vx = 0; me.air = false; landed(v); }
    } else if (me.target != null) {
      const d = me.target - me.x, v = speed() * dt;
      if (Math.abs(d) <= v) {
        me.x = me.target; me.target = null;
        const p = pending; pending = null; p?.res();
      } else {
        me.x += Math.sign(d) * v;
        setLook({ flip: d < 0, wheel: Math.round(((look.wheel + v / 44) % 1) * 12) / 12 });
      }
      if (supportY(me.x, me.y, me.layer) > me.y + 2) { me.air = true; me.vy = 0; }
    }
    place();
    if (!me.air && me.target == null && !me.script) { stopLoop?.(); stopLoop = null; }
  }

  // ---------------------------------------------------------------- hops (WS-40)
  // A move script is a list of timed phases {d, start(), f(k)}, k = 0..1 through the phase. It runs on the loop above.
  const ease = (k) => k * k * (3 - 2 * k);
  const lerp = (a, b, k) => a + (b - a) * k;
  const rnd = (a, b) => a + Math.random() * (b - a);
  function play(phases) {
    phases = phases.filter(Boolean);
    return new Promise((res, rej) => {
      pending = { res, rej };
      me.script = { phases, i: 0, t: 0 };
      phases[0].start?.();
      loopOn();
    });
  }
  function runScript(dt) {
    const s = me.script;
    s.t += dt;
    while (s.i < s.phases.length && s.t >= s.phases[s.i].d) {
      s.phases[s.i].f?.(1);
      s.t -= s.phases[s.i].d;
      s.phases[++s.i]?.start?.();
    }
    if (s.i < s.phases.length) { s.phases[s.i].f?.(s.t / s.phases[s.i].d); return; }
    me.script = null;
    setPose(1);
    const p = pending; pending = null; p?.res();
  }
  const spin = (dist) => setLook({ wheel: Math.round(((look.wheel + dist / 44) % 1) * 12) / 12 });
  const dust = (n = 5) => ctx.particles.burst({ x: me.x, y: me.y - 2, count: n, colors: ['rgba(210,214,222,.8)'], shapes: ['circle'], speed: 90, gravity: 120, life: 0.35, size: 3, spread: 70, angle: -90, layer: me.layer });

  // One ballistic arc from here to (x1, y1) with its top at `peak`: exact under gravity g, lands exactly on target.
  function arc(x1, y1, peak, g, each) {
    let x0, y0, tUp, T;
    return {
      get d() { return T; },
      init() {
        x0 = me.x; y0 = me.y;
        tUp = Math.sqrt((2 * Math.max(1, y0 - peak)) / g);
        T = tUp + Math.sqrt((2 * Math.max(1, y1 - peak)) / g);
      },
      f(k) {
        const t = k * T, px = me.x;
        me.x = lerp(x0, x1, k);
        me.y = y0 - g * tUp * t + 0.5 * g * t * t;
        spin(Math.abs(me.x - px) + 6);
        each?.(t, T, tUp);
      },
    };
  }
  // A phase whose duration is only known once it starts (the arc starts wherever the last phase left fsck).
  const arcPhase = (a, start) => {
    const ph = { d: 1, start() { a.init(); ph.d = a.d; start?.(); }, f: (k) => a.f(k) };
    return ph;
  };
  const headroom = () => H + 26 + me.lift;

  // Desk-lamp hop: a glance (sometimes), anticipation crouch leaning back, stretch on take-off leaning into the arc,
  // a slight stretch falling, squash on landing, overshoot, settle. The arms trail: up in the air, out on impact, down.
  function lampHop(x1, y1, opts = {}) {
    const dx = x1 - me.x, dir = Math.sign(dx) || (look.flip ? -1 : 1), rise = me.y - y1, big = rise > 120 || Math.abs(dx) > 240;
    const peak = Math.max(headroom(), Math.min(me.y, y1) - Math.min(130, Math.max(34, 26 + Math.abs(dx) * 0.16 + Math.max(0, rise) * 0.22)));
    const g = 2600, sq = big ? 0.66 : 0.76, lean = dir * (big ? 10 : 7);
    const a = arc(x1, y1, peak, g, (t, T, tUp) => {
      if (t < tUp) setPose(lerp(1.24, 1, t / tUp), lerp(lean, 0, t / tUp));
      else { const k = (t - tUp) / (T - tUp); setPose(lerp(1, 1.08, k), lerp(0, -dir * 5, k)); }
    });
    return play([
      !opts.chain && Math.random() < 0.35 && { d: rnd(0.18, 0.34), start: () => setLook({ face: 'look', flip: dir < 0 }), f: (k) => setPose(1, -dir * 3 * ease(k)) },
      { d: opts.chain ? rnd(0.08, 0.12) : rnd(0.13, 0.2), start: () => setLook({ flip: dir < 0, arm: 'down', pad: false }), f: (k) => setPose(lerp(1, sq, ease(k)), lerp(0, -dir * 5, ease(k))) },
      arcPhase(a, () => setLook({ arm: 'up', face: urgent ? 'strain' : 'idle' })),
      { d: 0.07, start: () => { setLook({ arm: 'work', pad: !!opts.pad }); if (!opts.pad) dust(big ? 6 : 4); }, f: (k) => setPose(lerp(0.74, 0.68, k), -dir * 4) },
      { d: 0.11, f: (k) => setPose(lerp(0.68, 1.08, ease(k)), lerp(-dir * 4, dir * 2, k)) },
      { d: opts.chain ? 0.08 : 0.16, start: () => setLook({ arm: 'down' }), f: (k) => setPose(lerp(1.08, 1, ease(k)), lerp(dir * 2, 0, k)) },
      big && !opts.chain && { d: 0.12, f: (k) => setPose(1 - 0.04 * Math.sin(k * Math.PI)) },
    ]);
  }

  // Spring hop: a coil pops out under the wheel (with an overshoot), compresses, fires, bounces in 1–3 arcs
  // (off the surfaces on the way, or a small "boing" in place before a tall one), compresses on the last landing
  // and retracts.
  function springHop(x1, y1, opts = {}) {
    const x0 = me.x, y0 = me.y, dx = x1 - x0, dir = Math.sign(dx) || (look.flip ? -1 : 1), rise = y0 - y1;
    const pts = [];
    if (rise > 260 && Math.abs(dx) < 320) pts.push([x0 + dir * 6, y0, 46]);           // boing… BOING
    const n = Math.max(1, Math.min(3, Math.ceil(Math.abs(dx) / 560)));
    for (let i = 1; i < n; i++) { const x = x0 + (dx * i) / n; pts.push([x, surfaceNear(x, lerp(y0, y1, i / n), me.layer), null]); }
    pts.push([x1, y1, null]);
    const g = 1900, L = 13;
    const phases = [{ d: 0.28, start: () => { setLook({ face: 'look', flip: dir < 0, pad: false, arm: 'down' }); if (Math.random() < 0.3) say(line('spring'), { rl: true }); },
      f: (k) => { me.lift = k < 0.6 ? 19 * ease(k / 0.6) : lerp(19, L, ease((k - 0.6) / 0.4)); setPose(lerp(1, 0.94, k)); } }];
    let fromY = y0;
    pts.forEach(([x, y, hgt], i) => {
      const top = hgt ? Math.min(fromY, y) - hgt : Math.min(fromY, y) - Math.min(240, Math.max(90, 70 + Math.abs(x - (i ? pts[i - 1][0] : x0)) * 0.18));
      fromY = y;
      phases.push({ d: 0.12, f: (k) => { me.lift = lerp(i ? 15 : L, 5, ease(k)); setPose(lerp(1, 0.8, k)); } });
      const a = arc(x, y, Math.max(H + 26 + 20, top), g, (t, T, tUp) => {
        const up = t < tUp, k = up ? t / tUp : (t - tUp) / (T - tUp);
        me.lift = up ? lerp(21, 16, k) : lerp(16, 15, k);
        setPose(up ? lerp(1.16, 1, k) : 1, up ? lerp(dir * 8, 0, k) : lerp(0, -dir * 4, k));
      });
      phases.push(arcPhase(a, () => setLook({ arm: 'up', face: 'idle' })));
      if (i < pts.length - 1) phases.push({ d: 0.06, start: () => dust(3), f: () => setPose(0.86) });
    });
    phases.push(
      { d: 0.1, start: () => { dust(5); setLook({ arm: 'work' }); }, f: (k) => { me.lift = lerp(15, 4, ease(k)); setPose(lerp(0.9, 0.72, k)); } },
      { d: 0.14, f: (k) => { me.lift = lerp(4, 12, ease(k)); setPose(lerp(0.72, 1.06, ease(k))); } },
      { d: 0.24, start: () => setLook({ arm: 'down' }), f: (k) => { me.lift = lerp(12, 0, ease(k)); setPose(lerp(1.06, 1, ease(k))); } },
      { d: 0.08, start: () => setLook({ pad: !!opts.pad }), f: () => {} },
    );
    return play(phases);
  }

  // ---------------------------------------------------------------- abortable jobs
  let token = 0;
  function abortJob() {
    token++;
    me.target = null;
    me.script = null;
    me.lift = 0; me.jx = 0;
    setPose(1);
    place();
    holeWait = false; defence = null; nudge = null;   // DS-22: an aborted job takes its pending defence with it
    const p = pending; pending = null; p?.rej(ABORT);
  }
  // Waits stretch while frozen: the job resumes where it was after the thaw (WS-40).
  const wait = (ms) => {
    const my = token;
    return new Promise((res, rej) => ctx.after(ms, () => {
      if (!alive || my !== token) return rej(ABORT);
      if (!frozen) return res();
      thawWaiters.push(() => (alive && my === token ? res() : rej(ABORT)));
    }));
  };
  function rollTo(x) {
    x = clampX(x);
    if (Math.abs(x - me.x) < 2) return Promise.resolve();
    return new Promise((res, rej) => { pending = { res, rej }; me.target = x; loopOn(); });
  }
  function crt(kind) {
    el.classList.remove('crt-on', 'crt-off');
    void el.offsetWidth;
    el.classList.add('crt-' + kind);
    return wait(kind === 'off' ? 350 : 420);
  }
  function placeAt(x, y, layer = me.layer, opts = {}) {
    Object.assign(me, { x: clampX(x), y, layer, air: false, target: null, lift: 0 });
    el.setLayer(layer);
    el.setActorState({ layer });
    setLook({ pad: !!opts.pad });
    place();
  }
  async function hopTo(x, y, layer = me.layer, opts = {}) {
    await crt('off');
    placeAt(x, y, layer, opts);
    await crt('on');
  }
  const trips = [];   // test hook (el.fsckDebug): how the last trips went
  const trip = (how, extra = {}) => { trips.push({ t: Date.now(), how, ...extra }); if (trips.length > 40) trips.shift(); };

  // With a sheet open the back layer is hidden behind it: fsck comes into the front layer from the nearer screen edge,
  // on the floor, with a hop in from off screen.
  async function enterFront(x) {
    const { w: sw, h: sh } = ctx.desktop.size(), left = x < sw / 2;
    Object.assign(me, { x: left ? -W : sw + W, y: sh - 2, layer: 'front', air: false, target: null, lift: 0 });
    el.setLayer('front');
    el.setActorState({ layer: 'front' });
    setLook({ pad: false });
    place();
    await lampHop(left ? rnd(50, 110) : sw - rnd(50, 110), sh - 2);
  }
  // …and leaves it the same way: down to the floor, then hopping (or bouncing) off the nearer edge.
  async function exitFront() {
    const { w: sw, h: sh } = ctx.desktop.size(), floor = sh - 2, left = me.x < sw / 2;
    if (me.y < floor - 4 || look.pad) {
      const nx = clampX(me.x + (left ? -50 : 50));
      await (floor - me.y > 320 ? springHop(nx, floor) : lampHop(nx, floor));
    }
    const out = left ? -W - 10 : sw + W + 10;
    if (Math.abs(out - me.x) > 520) return springHop(out, floor);
    while ((left ? me.x > -W : me.x < sw + W)) await lampHop(left ? Math.max(out, me.x - rnd(210, 290)) : Math.min(out, me.x + rnd(210, 290)), floor, { chain: true });
  }
  function switchLayer(layer) {
    me.layer = layer;
    el.setLayer(layer);
    el.setActorState({ layer });
  }

  // Getting somewhere (WS-40): roll on the same surface, a desk-lamp hop across small gaps, a spring hop across big
  // ones; now and then (8 %) the old CRT reboot, and always when nobody can see the trip (hidden, behind a sheet) or
  // it's too high to jump.
  async function go(x, y, layer = 'back', opts = {}) {
    x = clampX(x);
    const sheet = ctx.desktop.sheet();
    if (hidden || (sheet && layer === 'back' && me.layer === 'back')) { trip('unseen'); return placeAt(x, y, layer, opts); }   // 0 frames
    const far = Math.abs(x - me.x) + Math.abs(y - me.y) > 300 || layer !== me.layer;
    if (y < H + 30 || me.y - y > 760 || (far && Math.random() < 0.08)) {
      trip('reboot');
      if (far && Math.random() < 0.5) say(line('reboot'), { rl: true });
      if (me.layer === 'front' && layer === 'back' && sheet) { await crt('off'); placeAt(x, y, layer, opts); el.classList.remove('crt-off'); return; }   // back on behind the sheet
      return hopTo(x, y, layer, opts);
    }
    if (layer !== me.layer) {
      if (layer === 'front' && sheet) { trip('enter'); await enterFront(x); }
      else if (layer === 'back' && sheet) { trip('exit'); await exitFront(); return placeAt(x, y, 'back', opts); }
      else switchLayer(layer);   // no sheet: both layers look the same
    }
    const dx = x - me.x, adx = Math.abs(dx), rise = me.y - y;
    const flat = Math.abs(rise) < 4 && !opts.pad && !look.pad && onOneSurface(me.x, x, y, me.layer);
    if (flat && adx < 2) return;
    if (flat && (adx < 240 || (adx < 520 && Math.random() < 0.4))) { trip('roll', { dx: Math.round(adx) }); return rollTo(x); }
    if (flat) {
      trip('hops', { dx: Math.round(adx) });
      const n = Math.ceil(adx / 270);
      for (let i = 1; i <= n; i++) await lampHop(me.x + (x - me.x) / (n - i + 1), y, { chain: i > 1 });
      return;
    }
    if (adx <= 420 && rise <= 260) { trip('hop', { dx: Math.round(adx), rise: Math.round(rise) }); return lampHop(x, y, opts); }
    // A long way up (the floor to a hole, most often): not always one big spring. About half the time it rolls or
    // hops along its own surface to a launch spot first, sizes the jump up, then takes a lamp hop when the rise is
    // small or a straight-up boing… BOING when it's tall.
    const launch = launchSpot(x, rise);
    if (launch != null && Math.random() < 0.55) {
      const ld = Math.abs(launch - me.x), via = ld < 200 || (ld < 340 && Math.random() < 0.5) ? 'roll' : 'hops';   // a long roll drags
      if (via === 'roll') await rollTo(launch);
      else { const n = Math.ceil(Math.abs(launch - me.x) / 270); for (let i = 1; i <= n; i++) await lampHop(me.x + (launch - me.x) / (n - i + 1), me.y, { chain: i > 1 }); }
      const ax = Math.abs(x - me.x), up = rise <= 260 && ax <= 420;
      trip(up ? 'approach-hop' : 'approach-spring', { via, dx: Math.round(adx), rise: Math.round(rise) });
      if (Math.random() < 0.6) await sizeUp(Math.sign(x - me.x) || 1, rise);
      return up ? lampHop(x, y, opts) : springHop(x, y, opts);
    }
    trip('spring', { dx: Math.round(adx), rise: Math.round(rise) });
    return springHop(x, y, opts);
  }
  // Where to take off for a jump up to x: on the surface fsck stands on, short of the target (140–300 px for a lamp
  // hop, 20–110 px under it for a spring), or null when that surface doesn't reach far enough.
  function launchSpot(x, rise) {
    if (rise < 40) return null;
    const sw = ctx.desktop.size().w, floor = Math.abs(me.y - (ctx.desktop.size().h - 2)) < 3;
    const s = floor ? { x: 0, w: sw } : surfaces(me.layer).find((p) => Math.abs(p.y - me.y) < 3 && me.x > p.x + 6 && me.x < p.x + p.w - 6);
    if (!s) return null;
    const from = Math.sign(me.x - x) || 1, lx = clampX(x + from * (rise <= 260 ? rnd(140, 300) : rnd(20, 110)));
    if (lx < s.x + 10 || lx > s.x + s.w - 10 || Math.abs(lx - me.x) < 60) return null;
    return lx;
  }
  // Sizing up a jump: looks up at the target, leans back, a little bounce of the knees (sometimes a log line).
  function sizeUp(dir, rise) {
    if (Math.random() < 0.3) say(line('sizeUp', { dy: Math.round(rise) }), { rl: true });
    return play([
      { d: rnd(0.3, 0.5), start: () => setLook({ face: 'look', flip: dir < 0, arm: 'down' }), f: (k) => setPose(1, -dir * 6 * ease(k)) },
      { d: 0.22, f: (k) => setPose(1 - 0.07 * Math.sin(k * Math.PI), -dir * 6) },
      { d: rnd(0.12, 0.3), f: (k) => setPose(1, lerp(-dir * 6, 0, ease(k))) },
    ]);
  }

  // ---------------------------------------------------------------- speech (rate limited)
  let lastSay = 0, sayTimes = [];
  function say(text, opts = {}) {
    if (!text || (!ctx.settings.talk && !opts.force)) return;
    const now = Date.now();
    sayTimes = sayTimes.filter((t) => now - t < 60000);
    if (!opts.force && (now - lastSay < (opts.rl ? 20000 : 4000) || sayTimes.length >= 6)) return;
    lastSay = now; sayTimes.push(now);
    ctx.say(text, { anchor: el, channel: 'fsck', duration: opts.duration });
  }

  // ---------------------------------------------------------------- effects (one-shot overlays)
  function fx(layer, className, rect, html = '', ms = 1200) {
    const e = ctx.overlay.create({ layer, className, html });
    Object.assign(e.style, { transform: `translate(${Math.round(rect.x)}px, ${Math.round(rect.y)}px)`, width: Math.round(rect.w) + 'px', height: Math.round(rect.h) + 'px' });
    if (ms) ctx.after(ms, () => e.remove());
    return e;
  }
  const scan = (r, layer) => { fx(layer, 'fsck-scan', r, '', 850); return wait(850); };
  const stamp = (r, layer) => fx(layer, 'fsck-stamp', { x: r.x + r.w / 2 - 46, y: r.y + r.h / 2 - 16, w: 92, h: 32 }, 'EXIT 0', 1300);
  function patch(r, layer) {
    const e = fx(layer, 'fsck-patch', { x: r.x - 6, y: r.y - 6, w: r.w + 12, h: r.h + 12 }, '', 0);
    const w = r.w + 12, h = r.h + 12;
    const tape = [0.25, 0.55, 0.8].map((k) => `<rect class="tape" x="${-w * 0.1}" y="${h * k - 5}" width="${w * 1.2}" height="10" transform="rotate(-18 ${w / 2} ${h * k})"/>`).join('');
    const stitches = Array.from({ length: 7 }, (_, i) => { const x = (w / 8) * (i + 1); return `<path class="stitch" d="M${x - 4} ${h / 2 - 4}L${x + 4} ${h / 2 + 4}M${x + 4} ${h / 2 - 4}L${x - 4} ${h / 2 + 4}"/>`; }).join('');
    return {
      stage(s) { e.innerHTML = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" class="${s}">${tape}${s !== 'tape' ? stitches : ''}</svg>`; },
      remove() { e.remove(); },
    };
  }

  // ---------------------------------------------------------------- dock rendering
  let awake = false, sessionOn = false, stopped = false, cancelRun = null, nextRunAt = 0;
  const openTickets = () => T.list().filter(handles);
  function renderDock() {
    const fmt = (t) => new Date(t).toTimeString().slice(0, 5);
    const status = stopped ? 'stopped (SIGSTOP)' : awake ? 'active (running)' : 'active (sleeping)';
    const set = (sel, v) => { const n = $(sel); if (n.textContent !== String(v)) n.textContent = v; };
    set('.st', status);   // the frame title already says fsck.service (WS-9: the long line was cut off)
    const led = 'led ' + (stopped ? 'off' : look.led);
    if ($('.led').className !== led) $('.led').className = led;
    set('.next', stopped ? '—' : nextRunAt ? fmt(nextRunAt) : '—');
    set('.exit', String(stats.lastExit));
    set('.fixed', String(stats.fixed[dayKey()] || 0));
    set('.lost', String(stats.lost.length));
    set('.open', String(openTickets().length));
  }
  function setState(stat, led) { setLook({ stat, led: led || look.led }); el.setActorState({ state: { S: 'sleep', R: 'run', D: 'work', T: 'stopped', Z: 'crashed' }[stat] }); renderDock(); }

  // Home is on top of the dock. When the dock sits at the screen top, fsck stands beside it instead, on a spot
  // where it covers no other widget (WS-20): the right side, the left side, then under the dock (centre, left
  // end, right end). If all are taken it sleeps inside its own dock, so it never covers anyone else.
  function dockSpot() {
    const r = ctx.frame.getRect();
    if (r.y >= H + 8) return { x: r.x + r.w / 2, y: r.y };
    const { w: sw, h: sh } = ctx.desktop.size(), bottom = r.y + r.h, under = bottom + H + 4;
    const others = ctx.desktop.widgets().filter((w) => w.id !== ctx.id && !w.expanded).map((w) => w.rect);
    const free = ({ x, y }) => x - W / 2 >= 0 && x + W / 2 <= sw && y <= sh
      && !others.some((o) => x - W / 2 < o.x + o.w && x + W / 2 > o.x && y - H < o.y + o.h && y > o.y);
    const spots = [
      { x: r.x + r.w + W / 2 - 6, y: bottom }, { x: r.x - W / 2 + 6, y: bottom },
      { x: r.x + r.w / 2, y: under }, { x: r.x + W / 2, y: under }, { x: r.x + r.w - W / 2, y: under },
    ];
    return spots.find(free) || { x: r.x + r.w - W / 2 - 4, y: bottom - 2 };
  }
  function sitOnDock() {
    const d = dockSpot();
    Object.assign(me, { x: d.x, y: d.y, layer: 'back', air: false, target: null });
    el.classList.remove('crt-off');
    el.setLayer('back');
    setLook({ face: 'sleep', arm: 'down', pad: false, squish: 1, flip: false });
    place();
  }

  // ---------------------------------------------------------------- scheduling
  function schedule(ms = PERIOD[ctx.settings.patrol] || PERIOD.normal) {
    cancelRun?.();
    nextReason = 'cron';
    nextRunAt = Date.now() + ms;
    cancelRun = ctx.after(ms, () => startSession('cron'));
    renderDock();
  }
  let nextReason = 'cron';
  function soon(reason, delay) {
    if (sessionOn || stopped) return;
    if (reason === 'ticket' && nextReason === 'ticket' && nextRunAt <= Date.now() + delay) return;   // an earlier tear keeps its slot
    cancelRun?.();
    nextReason = reason;
    nextRunAt = Date.now() + delay;
    cancelRun = ctx.after(delay, () => startSession(reason));
    renderDock();
  }

  function handles(t) {
    if (t.claimedBy && t.claimedBy !== ctx.id) return false;
    if (t.kind === 'tear') return !!ctx.settings.autoTears;
    return t.kind in PRIORITY;
  }
  let preferId = null;
  // Tickets nobody answered about in this session (WS-14): asked again by the next session, not every round.
  const skipped = new Set(), counted = new Set();
  // A tear isn't picked before its due time (WS-40), not even by a session that is already running (a cron patrol,
  // the repair before it): the varied wait holds. A drop onto it (preferId) or a sev-3 update makes it due at once.
  const notDue = (t) => t.kind === 'tear' && (due.get(t.id) || 0) > Date.now();
  const dueTear = () => openTickets().some((t) => t.kind === 'tear' && !notDue(t));
  function pickTicket() {
    const list = T.list().filter((t) => handles(t) && !skipped.has(t.id) && (t.id === preferId || !notDue(t)));
    const pref = list.find((t) => t.id === preferId);
    preferId = null;
    const t = pref || list.sort((a, b) => b.sev - a.sev || PRIORITY[a.kind] - PRIORITY[b.kind] || a.born - b.born)[0] || null;
    if (t) due.delete(t.id);   // picked: never resumed again (a ticket left open, e.g. an unanswered error, waits for the cron, WS-14)
    return t;
  }

  async function startSession(reason) {
    if (sessionOn || stopped || !alive || carried) return;
    if (frozen) { thawWaiters.push(() => startSession(reason)); return; }   // after the thaw: never boot under the ice
    sessionOn = true;
    skipped.clear();
    let fixedAny = false;
    try {
      if (!awake) await boot();
      for (let round = 0; round < 12; round++) {
        const t = pickTicket();
        if (t) { if (await work(t)) fixedAny = true; continue; }
        if (pendingAlign) { await inspectAlignment(); continue; }
        if (reason === 'cron' && round === 0) { if (await patrol()) fixedAny = true; continue; }
        break;
      }
      if (reason === 'cron' && !fixedAny) { if (++stats.emptyPatrols >= 2) await sulk(); } else stats.emptyPatrols = 0;
      await shutdown();
    } catch (e) {
      if (e !== ABORT) ctx.log('fsck job failed', String(e?.stack || e));
    } finally {
      sessionOn = false;
      urgent = false;
      job = null;
      save();
      if (!stopped && !carried) { schedule(); resumeDue(); }
    }
  }

  async function boot() {
    awake = true;
    setState('R', lowPower ? 'amber' : 'green');
    setLook({ face: 'idle' });
    await crt('on');
    say(line('boot'), { force: true });
    await morningReport();
    await wait(700);
  }

  async function shutdown() {
    const d = dockSpot();
    if (me.layer !== 'back' || Math.abs(me.x - d.x) > 3 || Math.abs(me.y - d.y) > 3 || look.pad) await go(d.x, d.y, 'back');
    if (Math.random() < 0.3) say(line('sleepy', { next: Math.round((PERIOD[ctx.settings.patrol] || PERIOD.normal) / 60000) + ' min' }), { rl: true });
    setLook({ face: 'sleep', arm: 'down', pad: false, squish: 1, flip: false });
    awake = false;
    setState('S', 'blue');
  }

  async function sulk() {
    setLook({ face: 'sad', arm: 'down' });
    say(line('sad'), { force: true });
    await wait(5000 + Math.random() * 4000);
  }

  async function morningReport() {
    const today = dayKey();
    if (stats.lastReport === today || new Date().getHours() < 5) return;
    stats.lastReport = today;
    const y = new Date(); y.setDate(y.getDate() - 1);
    let uptime = '?';
    try { const s = await ctx.host.stats(); uptime = s.uptime > 86400 ? Math.floor(s.uptime / 86400) + 'd' : Math.floor(s.uptime / 3600) + 'h'; } catch { /* stats unavailable */ }
    say(line('morning', { errors: stats.errors, fixed: stats.fixed[dayKey(y)] || 0, uptime }), { force: true, duration: 6000 });
    stats.errors = 0;
    await wait(1200);
  }

  async function finishFix(kind, label = '') {
    setLook({ face: 'done', arm: 'up', progress: 1 });
    setState('R', lowPower ? 'amber' : 'green');
    stats.fixed[dayKey()] = (stats.fixed[dayKey()] || 0) + 1;
    stats.lastExit = 0;
    logLine(`${kind}${label ? ' ' + label : ''}: EXIT 0`);
    if (kind !== 'orphan') say(line('done'), { rl: kind === 'crack' });
    renderDock();
    await wait(1000);
    setLook({ face: 'idle', arm: 'down' });
    return true;
  }

  // ---------------------------------------------------------------- jobs
  const current = (id) => T.list().find((t) => t.id === id);
  async function work(t) {
    urgent = t.sev === 3;
    if (t.kind === 'tear') return repairTear(t);
    if (t.kind === 'crack') return sealCrack(t);
    if (t.kind === 'orphan') return collectOrphan(t);
    if (t.kind === 'error') return doctor(t);
    return false;
  }

  async function repairTear(t0) {
    let t = current(t0.id);
    if (!t || !T.claim(t.id)) return false;
    job = t.id;
    holeWait = true;   // DS-22: from the claim on, a defence is answered beside the hole
    let b = bbox(t.points);
    say(line('grumpy'), { rl: true });
    await go(b.x - 22, Math.min(ctx.desktop.size().h - 2, b.y + b.h + 6), 'front', { pad: true });
    // Someone is in the hole: wait beside it (WS-40: after arriving, so the wait is seen), renewing the claim.
    for (let i = 0; ((t = current(t0.id))?.busy || defence) && i < 6; i++) {   // DS-22: `|| defence`
      if (!i && !defence) say(line('occupied'), { rl: true });
      T.claim(t0.id);
      if (!defence) await waitOr(1500);                              // DS-22: wait(1500), cut short by a defence
      if (defence) { await answerDefence(b); T.claim(t0.id); i--; }  // DS-22: Orange shoos or argues
    }
    holeWait = false; defence = null;   // DS-22
    if (!t || !T.claim(t.id)) { job = null; return false; }
    b = bbox(t.points);
    setState('D', 'amber');
    say(`e2fsck: hole ${Math.round(t.x)},${Math.round(t.y)} · ${(t.area / 1000).toFixed(1)}k px²`, { force: true, duration: 2600 });
    await scan(b, 'front');
    const p = patch(b, 'front');
    const steps = [['tape', 0.35, 'work'], ['stitch', 0.7, 'up'], ['restore', 1, 'work']];
    for (const [stage, prog, arm] of steps) {
      p.stage(stage);
      setLook({ face: 'work', arm, progress: prog - 0.2 });
      if (stage === 'stitch') say(line('working'), { rl: true });
      await wait(stage === 'restore' ? 700 : 900);
      if (!T.progress(t.id, prog)) { p.remove(); setLook({ face: 'idle' }); job = null; return false; }
    }
    p.remove();
    stamp(b, 'front');
    job = null;
    return finishFix('tear');
  }

  async function sealCrack(t) {
    if (!T.claim(t.id)) return false;
    say(line('crack'), { rl: true });
    const r = t.r || 24;
    await go(t.x - r - 18, t.y + r + 20, 'back', { pad: true });
    setState('D', 'amber');
    const p = patch({ x: t.x - r, y: t.y - r, w: 2 * r, h: 2 * r }, 'back');
    for (const [stage, prog, arm] of [['tape', 0.35, 'work'], ['stitch', 0.7, 'up'], ['restore', 1, 'work']]) {
      p.stage(stage);
      setLook({ face: 'work', arm, progress: prog - 0.2 });
      await wait(700);
      if (!T.progress(t.id, prog)) { p.remove(); return false; }
    }
    p.remove();
    return finishFix('crack');
  }

  async function collectOrphan(t) {
    if (!T.claim(t.id)) return false;
    await go(t.x, supportY(t.x, t.y - 2, 'back'), 'back');
    setLook({ arm: 'up', face: 'look' });
    await wait(450);
    T.resolve(t.id, { x: me.x, y: me.y - H / 2 });
    stats.lost.unshift({ label: t.label || 'unnamed object', at: Date.now() });
    stats.lost = stats.lost.slice(0, 50);
    say(line('orphan', { label: t.label || 'object' }), { rl: true });
    return finishFix('orphan', t.label);
  }

  async function doctor(t) {
    const target = ctx.desktop.widgets().find((w) => w.id === t.target);
    if (!T.claim(t.id)) return false;
    if (!counted.has(t.id)) { counted.add(t.id); stats.errors++; }   // one crash counts once, however often fsck asks
    const r = target?.rect || { x: t.x - 40, y: t.y, w: 80 };
    await go(r.x + r.w - 30, r.y, 'back');
    setState('D', 'amber');
    setLook({ face: 'strain', arm: 'up' });
    say(line('error', { label: t.label }), { force: true, duration: 8000 });
    T.progress(t.id, 0.3);
    const choice = target ? await askRestart() : 'none';
    if (choice === 'restart') {
      ctx.desktop.restart(target.id);
      T.progress(t.id, 1);
      say(line('restarted'), { force: true });
      return finishFix('error', target.widget);
    }
    if (choice === 'timeout') {
      // Nobody answered: that's not a decision. The ticket stays open (the claim lapses), so the next run asks
      // again while it lives; nothing is logged as declined (WS-14).
      skipped.add(t.id);
      say(line('noAnswer'), { force: true });
      logLine(`error ${t.label}: no answer, left open`);
      setLook({ face: 'idle' });
      await wait(1500);
      return false;
    }
    T.resolve(t.id, { exit: 1 });
    stats.lastExit = 1;
    say(line('declined'), { force: true });
    logLine(`error ${t.label}: EXIT 1 (restart declined)`);
    renderDock();
    setLook({ face: 'sad' });
    await wait(1500);
    return false;
  }
  function askRestart() {
    const btn = ctx.overlay.create({ interactive: true, className: 'fsck-ask', layer: me.layer,
      html: '<button class="ws-btn primary">Restart</button><button class="ws-btn">Leave it</button>' });
    btn.style.transform = `translate(${Math.round(me.x - 70)}px, ${Math.round(me.y - H - 74)}px)`;
    const my = token;
    return new Promise((res, rej) => {
      const done = (v) => { btn.remove(); my === token ? res(v) : rej(ABORT); };
      const [yes, no] = btn.querySelectorAll('button');
      yes.onclick = () => done('restart');
      no.onclick = () => done('leave');
      ctx.after(18000, () => btn.isConnected && done('timeout'));
    });
  }

  // ---------------------------------------------------------------- patrol & health rounds
  async function patrol() {
    const ws = ctx.desktop.widgets().filter((w) => !w.expanded && w.id !== ctx.id).sort(() => Math.random() - 0.5).slice(0, 3);
    const check = Math.random() < 0.35 ? Math.floor(Math.random() * ws.length) : -1;   // DS-23: now and then Orange too
    for (const [i, w] of ws.entries()) {
      if (dueTear()) return false;   // a tear is due: the patrol can wait (WS-40)
      if (i === check) await checkCreature();   // DS-23
      await go(w.rect.x + w.rect.w / 2, w.rect.y, 'back');
      await scan({ x: w.rect.x, y: w.rect.y, w: w.rect.w, h: Math.min(w.rect.h, 160) }, 'back');
      say(line('patrol', { name: w.widget }), { rl: true });
      if (Math.random() < 0.25) say(line('proud'), { rl: true });
    }
    return (await health()) > 0;
  }

  let hotCount = 0;
  async function health() {
    if (!ctx.settings.health) return 0;
    let s;
    try { s = await ctx.host.stats(); } catch { return 0; }
    let issues = 0;
    lowPower = !!s.battery && s.battery.status !== 'Charging' && s.battery.percent < 20;
    if (lowPower) { setLook({ led: 'amber' }); say(line('battery', { bat: s.battery.percent }), { rl: true }); issues++; }
    hotCount = s.cpu > 85 ? hotCount + 1 : 0;
    if (hotCount >= 2 || s.cpu > 95) {
      const sys = ctx.desktop.widgets().find((w) => w.widget === 'sysmon' && !w.expanded);
      if (sys) await go(sys.rect.x + sys.rect.w - 24, sys.rect.y, 'back');
      say(line('cpuHot', { load: s.load[0].toFixed(2), cpu: Math.round(s.cpu) }), { force: true });
      for (let i = 0; i < 6; i++) {
        setLook({ arm: i % 2 ? 'fan' : 'up', face: 'strain' });
        ctx.particles.burst({ x: me.x - 30, y: me.y - H + 40, count: 3, colors: ['rgba(200,230,255,.8)'], shapes: ['circle'], speed: 120, gravity: -40, life: 0.6, size: 3, spread: 30, angle: 180, layer: me.layer });
        await wait(220);
      }
      issues++;
    }
    if (s.temp > 80) {
      setLook({ face: 'strain' });
      ctx.particles.burst({ x: me.x + 6, y: me.y - H + 26, count: 4, colors: ['#7fd4ff'], shapes: ['circle'], speed: 60, gravity: 300, life: 0.8, size: 4, layer: me.layer });
      say(line('heat', { temp: Math.round(s.temp) }), { rl: true });
      issues++;
    }
    if (s.mem.percent > 90) {
      setLook({ squish: 0.86 });
      say(line('memFull', { mem: Math.round(s.mem.percent) }), { rl: true });
      await wait(1500);
      setLook({ squish: 1 });
      issues++;
    }
    setLook({ face: 'idle', arm: 'down' });
    return issues;
  }

  // ---------------------------------------------------------------- alignment inspector
  let prevRects = new Map(ctx.desktop.widgets().map((w) => [w.id, { ...w.rect }]));
  let pendingAlign = null;
  function alignment(w) {
    const r = w.rect;
    let best = null;
    for (const o of ctx.desktop.widgets()) {
      if (o.id === w.id || o.expanded) continue;
      const q = o.rect;
      for (const [a, b] of [[r.x, q.x], [r.x + r.w, q.x + q.w], [r.y, q.y], [r.y + r.h, q.y + q.h], [r.x, q.x + q.w], [r.x + r.w, q.x]]) {
        const d = Math.abs(a - b);
        if (d <= 24 && (!best || d < best.d)) best = { d, other: o.widget };
      }
    }
    return best;
  }
  async function inspectAlignment() {
    const id = pendingAlign;
    pendingAlign = null;
    const w = ctx.desktop.widgets().find((x) => x.id === id);
    if (!w || w.expanded) return;
    await go(w.rect.x + w.rect.w / 2, w.rect.y, 'back');
    fx('back', 'fsck-level', { x: w.rect.x + w.rect.w / 2 - 40, y: w.rect.y - 8, w: 80, h: 8 }, '<i></i>', 1700);
    setLook({ face: 'look', arm: 'up' });
    await wait(900);
    const a = alignment(w);
    if (!a) say(line('free', { name: w.widget }), { rl: true });
    else if (a.d <= 4) say(line('aligned', { name: w.widget, other: a.other }), { force: true });
    else say(line('misaligned', { name: w.widget, px: a.d }), { force: true });
    await wait(900);
    setLook({ face: 'idle', arm: 'down' });
  }

  // ---------------------------------------------------------------- user interaction
  let down = null, clicks = [];
  el.addEventListener('pointerdown', (e) => {
    down = { x: e.clientX, y: e.clientY, moved: false };
    try { el.setPointerCapture(e.pointerId); } catch { /* synthetic */ }
  });
  el.addEventListener('pointermove', (e) => {
    if (!down) return;
    if (!down.moved && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) {
      down.moved = true;
      carried = true;
      if (frozen) thaw(true);
      if (sessionOn) say(line('interrupted'), { force: true });
      abortJob();
      el.classList.remove('crt-on', 'crt-off');   // an interrupted hop must not leave it switched off
      setLook({ face: 'dizzy', pad: false });
    }
    if (carried) {
      me.vx = Math.max(-500, Math.min(500, (e.clientX - me.x) * 10));
      me.x = clampX(e.clientX);
      me.y = e.clientY + H * 0.6;
      place();
    }
  });
  el.addEventListener('pointerup', () => {
    if (carried) {
      carried = false;
      awake = true;
      me.air = true;
      me.vy = 0;
      dropAt = { x: me.x, y: me.y - H / 2 };
      loopOn();
    } else if (down) onClick();
    down = null;
  });
  el.addEventListener('dblclick', () => say(statusLine(), { force: true, duration: 5000 }));
  let dropAt = null;

  function onClick() {
    if (frozen) { say(line('iceClick'), { force: true }); return thaw(true); }
    const now = Date.now();
    clicks = clicks.filter((t) => now - t < 3000);
    clicks.push(now);
    if (clicks.length >= 5) return say(line('spam'), { force: true });
    if (!awake && !sessionOn) return startSession('poke');
    say(line('click'), { force: true, duration: 1800 });
  }
  function statusLine() {
    const up = Math.round(performance.now() / 60000);
    return `uptime ${up}m · fixed today ${stats.fixed[dayKey()] || 0} · lost+found ${stats.lost.length} · last exit ${stats.lastExit}`;
  }

  function landed(v) {
    if (v > 900) {
      setLook({ face: 'crash' });
      setState('Z', 'red');
      say(line('thrown'), { force: true });
      ctx.after(1200, resume);
    } else resume();
  }
  // After being carried: dropping fsck onto a tear makes it repair that tear first.
  function resume() {
    const sheet = ctx.desktop.sheet();
    const hit = dropAt && sheet?.tears.find((t) => inPoly(dropAt.x, dropAt.y, t.points));
    dropAt = null;
    if (hit) preferId = hit.id;
    setLook({ face: 'idle' });
    startSession('resume');
  }

  // ---------------------------------------------------------------- events
  ctx.on('ticket', ({ type, ticket }) => {
    renderDock();
    if (stopped || !handles(ticket)) return;
    if (type === 'update' && ticket.kind === 'tear' && ticket.sev === 3) { due.set(ticket.id, Date.now()); return soon('ticket', 300); }   // the user wants it gone
    if (type !== 'open') return;
    const ms = ticket.kind === 'tear' ? repairWait(ticket) : 2500;
    due.set(ticket.id, Date.now() + ms);
    soon('ticket', ms);
  });
  // A ticket that opened during a session (after its last pick) keeps its due time for when the session ends.
  const due = new Map();
  function resumeDue() {
    const open = new Set(openTickets().map((t) => t.id));
    let next = Infinity;
    for (const [id, at] of due) { if (!open.has(id) || skipped.has(id)) due.delete(id); else next = Math.min(next, at); }
    if (next < Infinity) soon('ticket', Math.max(300, next - Date.now()));
  }
  // When a tear gets repaired (WS-40): not always at once. The `repairDelay` setting is the minimum; on top of it
  // 20 % come within 4 s, 55 % after 10–20 s, 25 % after 20–50 s, never later than 55 s after the tear opened, so
  // travel, waits and the repair end well inside the host's 90 s TTL.
  // The `repairDelay` setting picks the style: 0 = right away (0–4 s), 8 (default) = the varied mix above, 30 = patient
  // (the mix, but never before 30 s). The cap shrinks by 15 s for every tear already waiting before this one, since
  // repairs run one after another (~10–15 s each with travel): the third of three tears still ends inside the TTL.
  function repairWait(t) {
    const r = Math.random(), d = Number(ctx.settings.repairDelay) || 0;
    const pick = d === 0 || r < 0.2 ? rnd(0, 4000) : r < 0.75 ? rnd(10000, 20000) : rnd(20000, 50000);
    const ahead = openTickets().filter((o) => o.kind === 'tear' && o.id !== t.id && o.born <= (t.born || Date.now())).length;
    const cap = Math.max(4000, 55000 - 15000 * ahead);
    const ms = Math.min(cap - (Date.now() - (t.born || Date.now())), Math.max(d > 8 ? d * 1000 : 0, pick));
    waits.push(Math.round(ms));
    if (waits.length > 40) waits.shift();
    return Math.max(0, ms) + 300;
  }
  const waits = [];   // test hook (el.fsckDebug)
  ctx.on('layout', (list) => {
    const moved = list.find((w) => {
      const p = prevRects.get(w.id);
      return p && w.id !== ctx.id && !w.expanded && (p.x !== w.rect.x || p.y !== w.rect.y);
    });
    prevRects = new Map(list.map((w) => [w.id, { ...w.rect }]));
    if (moved && ctx.settings.align) { pendingAlign = moved.id; soon('align', 1500); }
    if (!awake && !sessionOn && !carried) sitOnDock();
  });
  // Mochi likes to "help", which slows fsck down.
  ctx.every(3000, () => {
    if (!awake) return;
    const near = ctx.desktop.actors().some((a) => a.role === 'pet' && a.layer === me.layer && Math.abs(a.rect.x + a.rect.w / 2 - me.x) < 70);
    if (near && !mochiNear) say(line('mochi'), { rl: true });
    mochiNear = near;
  });
  ctx.on('settings', () => { draw(); if (!sessionOn) schedule(); });
  ctx.on('visibility', ({ visible }) => { hidden = !visible; });
  ctx.on('actor-poke', onPoke);
  ctx.on('theme', draw);

  // ---------------------------------------------------------------- pokes from other creatures (WS-39, WS-40)
  // freeze: iced over, STAT T, shivering, the job paused (waits stretch, the claim is renewed); then it thaws,
  // grumbles and carries on. A click cracks the ice early. Frozen in mid-hop: it freezes when it lands.
  let frozen = null, job = null, pendingFreeze = 0;
  const thawWaiters = [];
  function freeze(ms) {
    if (carried || stopped) return;
    if (frozen) return;
    if (me.script || me.air) { pendingFreeze = ms; return awaitLanding(); }
    const before = { stat: look.stat, led: look.led, face: look.face };
    frozen = { until: Date.now() + ms, before, timers: [] };
    setLook({ ice: true, face: 'cold', led: 'blue' });
    setState('T');
    ctx.particles.burst({ x: me.x, y: me.y - H / 2, count: 10, colors: ['#e0fbfc', '#bde0fe', '#ffffff'], shapes: ['circle'], speed: 140, gravity: 60, life: 0.6, size: 3, spread: 360, layer: me.layer });
    say(line('frozen'), { force: true, duration: 2200 });
    if (job) T.claim(job);
    // shiver in short bursts (8 fps for 0.5 s, every ~1.4 s): the only frames while frozen
    const burst = () => {
      if (!frozen) return;
      for (let i = 0; i < 4; i++) frozen.timers.push(ctx.after(i * 125, () => { if (frozen) { me.jx = i % 2 ? -1.5 : 1.5; place(); } }));
      frozen.timers.push(ctx.after(500, () => { if (frozen) { me.jx = 0; place(); } }));
      if (Math.random() < 0.35) frozen.timers.push(ctx.after(600, () => frozen && say(line('shiver'), { rl: true })));
      frozen.timers.push(ctx.after(rnd(1200, 1600), burst));
    };
    frozen.timers.push(ctx.after(700, burst));
    frozen.timers.push(ctx.after(ms, () => thaw(false)));
  }
  function awaitLanding() {
    const check = () => {
      if (!alive || !pendingFreeze) return;
      if (me.script || me.air) return ctx.after(100, check);
      const ms = pendingFreeze; pendingFreeze = 0; freeze(ms);
    };
    ctx.after(100, check);
  }
  function thaw(early) {
    if (!frozen) return;
    const f = frozen;
    frozen = null;
    for (const c of f.timers) c();
    me.jx = 0;
    const asleep = !awake && !sessionOn;   // frozen in its sleep: it thaws back into its sleep (face, LED, STAT S)
    setLook({ ice: false, face: asleep ? 'sleep' : 'strain', led: asleep ? 'blue' : f.before.led === 'blue' && awake ? (lowPower ? 'amber' : 'green') : f.before.led });
    setState(asleep ? 'S' : f.before.stat === 'T' || f.before.stat === 'S' ? 'R' : f.before.stat);
    ctx.particles.burst({ x: me.x, y: me.y - H / 2, count: 14, colors: ['#e0fbfc', '#a2d2ff', '#ffffff'], shapes: ['square'], speed: 220, gravity: 900, life: 0.7, size: 3, spread: 360, layer: me.layer });
    if (!early) say(line('thaw'), { force: true });
    if (job) T.claim(job);
    ctx.after(700, () => { if (!frozen && look.face === 'strain') setLook({ face: 'idle' }); });
    if (me.target != null || me.script || me.air) loopOn();
    place();
    for (const w of thawWaiters.splice(0)) w();
  }
  const pokeFace = (face, ms = 1200) => {
    if (frozen || carried) return;
    const was = look.face;
    setLook({ face });
    ctx.after(ms, () => { if (!frozen && look.face === face) setLook({ face: was }); });
  };
  function onPoke({ kind, data, from }) {
    if (kind === 'freeze') return freeze(Number(data?.ms) || 3000);
    if (frozen) return;
    if (kind === 'tease' && (data?.defence === 'shoo' || data?.defence === 'argue')) return onDefence(data.defence);   // DS-22
    if (from?.actor?.role === 'creature' && onCreature(kind, from.actor)) return;   // DS-23
    if (kind === 'pet') { pokeFace('done'); say(line('pet'), { rl: true }); }
    else if (kind === 'greet') { if (awake) { pokeFace('look'); say(line('greet'), { rl: true }); } }
    else if (kind === 'tease') { pokeFace('strain'); say(line('tease'), { rl: true }); }
    else if (kind === 'tag') { pokeFace('look'); say(line('tag'), { rl: true }); }
  }

  // ---------------------------------------------------------------- DS-22: Orange defends his hole
  // DeskSprite pokes `tease` with data.defence (WS-39 actor-poke) while fsck waits beside his busy hole: 'shoo' makes
  // it flinch, scoot back and keep its distance for 2–3 s before it hops back in; 'argue' gets an answer after a beat,
  // and now and then the last word. Away from the hole it's only a face and a line. The claim is renewed throughout.
  let holeWait = false, defence = null, nudge = null;
  function onDefence(kind) {
    if (!holeWait || !job) { pokeFace('strain'); say(line(kind === 'shoo' ? 'shooed' : 'argue'), { rl: true }); return; }   // not at a hole
    defence = kind;
    nudge?.();
  }
  // wait(ms), but a defence ends it at once (waits still stretch while frozen)
  function waitOr(ms) {
    return new Promise((res, rej) => {
      let done = false;
      const fin = (ok, e) => { if (done) return; done = true; nudge = null; ok ? res() : rej(e); };
      nudge = () => fin(true);
      wait(ms).then(() => fin(true), (e) => fin(false, e));
    });
  }
  async function answerDefence(b) {
    const kind = defence, hole = b.x + b.w / 2, facing = { flip: hole < me.x };
    defence = null;
    if (kind === 'shoo') {
      const x0 = me.x, y0 = me.y, away = Math.sign(me.x - hole) || -1, pad = look.pad;
      say(line('shooed'), { force: true, duration: 2200 });
      // a flinch, then a small scoot backwards, still facing the hole, arms up
      const a = arc(clampX(me.x + away * rnd(70, 110)), y0, Math.max(headroom(), y0 - rnd(22, 34)), 2600, (t, T, tUp) => setPose(t < tUp ? lerp(1.14, 1, t / tUp) : 1, -away * 6));
      await play([
        { d: 0.12, start: () => setLook({ face: 'strain', arm: 'up', ...facing }), f: (k) => setPose(lerp(1, 0.8, ease(k)), -away * 4 * k) },
        arcPhase(a, () => setLook(facing)),
        { d: 0.08, start: () => setLook({ pad }), f: (k) => setPose(lerp(0.84, 0.8, k)) },
        { d: 0.16, f: (k) => setPose(lerp(0.8, 1, ease(k))) },
      ]);
      setLook({ face: 'look', arm: 'down', ...facing });
      await wait(rnd(2000, 3000));
      if (Math.random() < 0.5) say(line('shooBack'), { rl: true });
      await lampHop(x0, y0, { pad, chain: true });
      return;
    }
    // argue: Orange has the first word; fsck answers after a beat (arm up, a finger in the air), sometimes the last
    setLook({ face: 'look', ...facing });
    await wait(1300);
    setLook({ face: 'strain', arm: 'up' });
    say(line('argue'), { force: true, duration: 2600 });
    await wait(2700);
    setLook({ face: 'idle', arm: 'down' });
    if (Math.random() < 0.5) { await wait(900); say(line('argueLast'), { force: true, duration: 1800 }); }
  }

  // ---------------------------------------------------------------- DS-23: Orange (DeskSprite's creature)
  // He waves when fsck wakes up and heckles its repairs (WS-39 pokes `greet`, `tease`); fsck turns to him and answers
  // by name, past its 20 s chatter limit but at most once per 15 s, so the exchange isn't lost. On ≤ 35 % of its
  // patrols it checks on him: goes up beside him (never onto him), scans him, logs him and pokes him (`scan`), and
  // he answers. Nothing runs between pokes and patrols: no timers, no polling.
  // His lines go past the chatter limits (`force`), but never past "Talks" off: then fsck only turns, looks and scans.
  let creatureSaid = 0;
  const sayC = (text, duration) => ctx.settings.talk && say(text, { force: true, duration });
  function answerCreature(text) {
    if (!ctx.settings.talk || Date.now() - creatureSaid < 15000) return;
    creatureSaid = Date.now();
    say(text, { force: true, duration: 2400 });
  }
  function onCreature(kind, a) {
    const name = String(a.name || 'creature').slice(0, 24), cx = a.rect.x + a.rect.w / 2;
    if (kind === 'greet' && awake) {
      ctx.after(rnd(500, 900), () => {
        if (frozen || carried || stopped) return;
        if (!me.script && !me.air && me.target == null) setLook({ flip: cx < me.x });   // only while standing: a roll keeps its heading
        pokeFace('look', 1600);
        answerCreature(line('orangeHi', { name }));
      });
      return true;
    }
    if (kind === 'tease' && job) {
      ctx.after(rnd(600, 1000), () => { if (frozen || carried || stopped) return; pokeFace('strain'); answerCreature(line('teasedWork')); });
      return true;
    }
    return false;
  }
  async function checkCreature() {
    const find = () => ctx.desktop.actors().find((a) => a.role === 'creature' && a.layer === 'back' && a.state !== 'sleep' && a.state !== 'fight');
    let c = find();
    if (!c || ctx.desktop.sheet()) return;
    const cx0 = c.rect.x + c.rect.w / 2, feet = c.rect.y + c.rect.h - 6, gap = c.rect.w / 2 + W / 2 + 16;
    // beside him on his own surface when there's room (his widget or the floor), else on the floor under him
    const surf = surfaces('back').find((p) => Math.abs(p.y - feet) < 16 && cx0 > p.x && cx0 < p.x + p.w);
    const fits = (x) => !surf || (x - W / 2 > surf.x + 4 && x + W / 2 < surf.x + surf.w - 4);
    // DS-23: a side counts only if it's on screen too (near an edge clampX would pull the spot back onto him)
    const onScreen = (x) => clampX(x) === x, ok = (x) => fits(x) && onScreen(x);
    const sides = [cx0 + (me.x < cx0 ? -gap : gap), cx0 + (me.x < cx0 ? gap : -gap)];
    let x = sides.find(ok), y;
    if (x != null) y = surf ? surf.y : ctx.desktop.size().h - 2;
    else if (surf) { x = clampX(sides.find(onScreen) ?? sides[1]); y = ctx.desktop.size().h - 2; }   // no room up there: the floor under him
    else return;                                                     // on the floor with no room on either side: no scan
    await go(x, y, 'back');
    c = find();
    const name = String(c?.name || 'creature').slice(0, 24);
    if (!c || Math.abs(c.rect.x + c.rect.w / 2 - me.x) > 220) { sayC(line('suspectGone')); return; }
    setLook({ face: 'look', flip: c.rect.x + c.rect.w / 2 < me.x });
    const scanned = scan({ x: c.rect.x - 4, y: c.rect.y - 4, w: c.rect.w + 8, h: c.rect.h + 8 }, 'back');
    ctx.desktop.poke(c.id, { kind: 'scan' });
    sayC(line('suspect', { name }), 2200);   // closes before his answer (2.3 s, DeskSprite)
    logLine(`PID ${name}: scanned, suspicious`);
    await scanned;
    await wait(1600);
  }

  // ---------------------------------------------------------------- menu
  ctx.menu.add({ icon: '▶', label: 'Run fsck now', action: () => { cancelRun?.(); startSession('cron'); } });
  ctx.menu.add({ icon: '≡', label: 'Show log', action: () => say(stats.log.slice(-4).map((l) => l.msg).join(' · ') || 'Log is empty.', { force: true, duration: 6000 }) });
  ctx.menu.add({ icon: '⏸', label: 'SIGSTOP / SIGCONT', action: () => {
    stopped = !stopped;
    if (stopped) { if (frozen) thaw(true); abortJob(); cancelRun?.(); setLook({ face: 'sleep', led: 'off' }); setState('T'); say('SIGSTOP received. Frozen.', { force: true }); }
    else { setState('S', 'blue'); say('SIGCONT. Resuming schedule.', { force: true }); schedule(); }
  } });

  // ---------------------------------------------------------------- start
  sitOnDock();
  setState('S', 'blue');
  draw();
  schedule(45000 + Math.random() * 30000);   // first check shortly after login
  // Test hook, off unless the page sets localStorage 'ws-debug-fsck' = '1' before fsck mounts (read-only, no cost).
  let debugOn = false;
  try { debugOn = localStorage.getItem('ws-debug-fsck') === '1'; } catch { /* no storage */ }
  if (debugOn) el.fsckDebug = { trips, waits, get frozen() { return !!frozen; }, get job() { return job; }, get look() { return { ...look }; }, sample: (t) => repairWait(t), get me() { return { ...me, pad: look.pad, layer: me.layer }; } };
  return () => { alive = false; abortJob(); };
}
