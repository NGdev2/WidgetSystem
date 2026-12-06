// Mochi: a demo creature for the WidgetSystem API. The widget box is its "nest"; the
// creature itself is an interactive overlay element that roams the whole desktop and
// uses other widgets as platforms.
const G = 1500;              // gravity px/s²
const TALL = 50;             // Mochi's height above its feet (style.css: .pet height / margin-top)
const HEAD = TALL + 4;       // feet never go higher than this, so the head stays on screen (WS-2)
const ROOM = 120;            // a surface this close to the top edge leaves no room for Mochi + a speech bubble
const PHRASES = ['hi!', 'nice wallpaper', '♪ la la la', 'what are we doing today?', 'boop', 'I like it up here',
  'don\'t forget to drink water', '*yawn*', 'you\'re doing great', 'is it snack time?'];

export function mount(ctx) {
  // ---------- stats (decay while the computer is off, too)
  const now = () => Date.now() / 1000;
  const st = ctx.storage.get('stats', { food: 80, fun: 80, energy: 90, t: now() });
  const decay = (sec) => {
    const k = sec / 3600;
    st.food = clamp(st.food - 9 * k);
    st.fun = clamp(st.fun - 12 * k);
    st.energy = clamp(st.energy + (pet.sleeping ? 30 : -6) * k);
  };
  const pet = { x: 0, y: 0, vx: 0, vy: 0, ground: false, dir: 1, target: null, sleeping: false, dragged: false, next: 2 };
  decay(Math.min(now() - st.t, 86400));
  st.t = now();
  const save = () => { st.t = now(); ctx.storage.set('stats', st); };

  // ---------- nest UI
  ctx.root.innerHTML = `<div class="nest">
    <div class="top"><span class="name"></span><span class="mood"></span></div>
    ${[['food', '🍎'], ['fun', '🎾'], ['energy', '⚡']]
      .map(([k, i]) => `<div class="stat" data-k="${k}"><span>${i}</span><div class="ws-seg">${'<i></i>'.repeat(10)}</div></div>`).join('')}
    <div class="btns"><button class="ws-btn" data-a="feed" title="Feed">🍎</button><button class="ws-btn" data-a="play" title="Play">🎾</button><button class="ws-btn" data-a="call" title="Call home">🏠</button></div>
  </div>`;
  // Runs every 5 s: write only what changed (any DOM write repaints the whole layer).
  const setText = (sel, t) => { const n = ctx.root.querySelector(sel); if (n.textContent !== t) n.textContent = t; };
  const renderNest = () => {
    setText('.name', ctx.settings.name);
    for (const k of ['food', 'fun', 'energy']) {
      const n = Math.round(st[k] / 10), level = st[k] < 25 ? 'hot' : st[k] < 45 ? 'warn' : 'on';
      ctx.root.querySelectorAll(`[data-k=${k}] .ws-seg i`).forEach((seg, i) => { const c = i < n ? level : ''; if (seg.className !== c) seg.className = c; });
    }
    setText('.mood', pet.sleeping ? 'sleeping 💤' : mood() > 60 ? 'happy' : mood() > 30 ? 'okay' : 'needs you');
  };
  const mood = () => (st.food + st.fun + st.energy) / 3;

  // ---------- creature
  const el = ctx.overlay.create({ interactive: true, className: 'pet', actor: { role: 'pet', name: ctx.settings.name, kind: 'blob' },
    html: '<div class="shadow"></div><div class="body"><div class="eye l"></div><div class="eye r"></div><div class="cheek l"></div><div class="cheek r"></div><div class="mouth"></div></div><div class="zzz">z</div>' });
  const body = el.querySelector('.body');
  const applyColor = () => el.style.setProperty('--c', ctx.settings.color);
  applyColor();

  // Home is the top of the nest. When the nest sits too close to the top edge, Mochi lives on a little
  // porch beside it instead (like fsck beside its dock), and surfaces that high aren't stood on (WS-2).
  const porch = () => {
    const r = ctx.frame.getRect(), w = 80;
    if (r.y >= ROOM) return null;
    const right = r.x + r.w + w + 8 <= ctx.desktop.size().w;
    return { x: right ? r.x + r.w : r.x - w, y: r.y + r.h, w, h: 0, porch: true, id: 'porch' };
  };
  const homeSpot = () => {
    const p = porch(), r = ctx.frame.getRect();
    return p ? { x: p.x + p.w / 2, y: p.y } : { x: r.x + r.w / 2, y: r.y };
  };
  let platforms = [];
  const updatePlatforms = (list = ctx.desktop.widgets()) => {
    platforms = list.filter((w) => !w.expanded && w.rect.y >= ROOM).map((w) => ({ ...w.rect, id: w.id }));
    const p = porch();
    if (p) platforms.push(p);
    if (!pet.ground || pet.dragged) return;
    // The nest was dragged up too high with Mochi on it: hop onto the porch instead of falling off. And the other
    // way round: the nest moved back down, so the porch Mochi stood on is gone: hop onto the nest (WS-26).
    if ((p && pet.on === ctx.id) || (!p && pet.on === 'porch')) goHome();
    else if (groundY() !== pet.y) wakeLoop();       // the platform under Mochi moved: follow it now
  };
  updatePlatforms();
  ctx.on('layout', updatePlatforms);

  const floor = () => ctx.desktop.size().h;
  // Highest surface under x at or below y.
  // `only`: count just that platform (and the floor), e.g. home while jumping home.
  const support = (x, y, only = null) => {
    let best = floor();
    for (const r of platforms) if ((!only || r.id === only) && x > r.x + 8 && x < r.x + r.w - 8 && r.y >= y - 3 && r.y < best) best = r.y;
    return best;
  };
  const surfaceOf = (y) => platforms.find((r) => Math.abs(r.y - y) < 3 && pet.x > r.x && pet.x < r.x + r.w);
  // While standing, Mochi follows the platform it stands on (pet.on), however far that one moved between
  // two checks (a nest being dragged); otherwise its feet go to the highest surface under it.
  const standing = () => pet.on && platforms.find((r) => r.id === pet.on && pet.x > r.x + 8 && pet.x < r.x + r.w - 8);
  const groundY = () => standing()?.y ?? support(pet.x, pet.y);
  const onAt = (y) => platforms.find((r) => r.y === y && pet.x > r.x + 8 && pet.x < r.x + r.w - 8)?.id ?? null;

  // start at home: on top of the nest, or on its porch
  const home = homeSpot();
  pet.x = home.x;
  pet.y = home.y;
  pet.ground = true;
  pet.on = onAt(pet.y);

  // A ballistic jump through (x, y). The flight time is long enough that Mochi is already falling when
  // it gets there (the landing test needs vy > 0): a target far above used to be passed while still
  // rising, and Mochi flew on to the screen edge (WS-3). The target must leave head room (HEAD).
  function jumpTo(x, y) {
    y = Math.max(HEAD, y);
    const dy = y - pet.y, vLand = 160;               // px/s, still falling at the target
    const T = Math.max(0.55 + Math.min(0.5, Math.abs(x - pet.x) / 1200), (vLand + Math.sqrt(vLand * vLand - 2 * G * Math.min(0, dy))) / G);
    pet.vx = (x - pet.x) / T;
    pet.vy = dy / T - 0.5 * G * T;
    pet.ground = false;
    pet.on = null;
    pet.target = null;          // a walk in progress would carry on after landing (off the porch)
    pet.dir = Math.sign(pet.vx) || pet.dir;
    squash(0.8, 1.2);
    wakeLoop();
  }
  // Jump home (feed, call, the nest dragged up). If home moved during the flight, Mochi hops again on
  // landing, up to twice.
  let homing = 0;
  function goHome() { const h = homeSpot(); jumpTo(h.x, h.y); homing = 3; }
  function squash(sx, sy) {
    body.style.transform = `scale(${sx},${sy})`;
    ctx.after(140, () => { body.style.transform = ''; });
  }

  function decide() {
    if (pet.sleeping) return;
    const r = Math.random();
    const speed = ctx.settings.speed;
    pet.next = (10 + Math.random() * 14) / speed; // calm: mostly resting, short trips (each trip costs paints, WS-19)
    const surf = surfaceOf(pet.y);
    if (r < 0.35 && platforms.length) {
      // jump to another widget (or the floor)
      const opts = platforms.filter((p) => p !== surf && !p.porch);
      const p = opts[(Math.random() * opts.length) | 0];
      if (p && Math.abs(p.x + p.w / 2 - pet.x) < 900) return jumpTo(p.x + 20 + Math.random() * (p.w - 40), p.y);
    }
    if (r < 0.8) {
      const lo = Math.max(surf ? surf.x + 14 : 30, pet.x - 120);   // short walks: every waddle step is a paint
      const hi = Math.min(surf ? surf.x + surf.w - 14 : ctx.desktop.size().w - 30, pet.x + 120);
      pet.target = lo + Math.random() * Math.max(0, hi - lo);
    } else if (r < 0.9 && ctx.settings.talk) {
      ctx.say(st.food < 30 ? 'I\'m hungry…' : st.fun < 30 ? 'play with me?' : PHRASES[(Math.random() * PHRASES.length) | 0], { anchor: el });
    }
  }

  let lastTf = '', stopLoop = null, sinceDraw = 0, waddle = 0;
  const settled = () => pet.ground && pet.target == null && !pet.dragged;
  // Even an empty animation loop costs CPU, so it only runs while Mochi is moving.
  function wakeLoop() {
    if (!stopLoop) stopLoop = ctx.raf(step, { fps: 30 });
  }
  function step(dt) {
    if (!pet.dragged) {
      if (!pet.ground) {
        const prevY = pet.y;
        pet.x += pet.vx * dt;
        pet.y += pet.vy * dt + 0.5 * G * dt * dt;   // exact under constant gravity, so jumpTo()'s aim holds (WS-3)
        pet.vy += G * dt;
        if (pet.y < HEAD) { pet.y = HEAD; pet.vy = Math.max(0, pet.vy); }   // bonk: the head stays on screen
        // Jumping home, Mochi passes over other widgets on the way instead of landing on one (WS-26).
        const s = support(pet.x, prevY, homing ? (porch() ? 'porch' : ctx.id) : null);
        if (pet.vy > 0 && pet.y >= s) {
          pet.y = s; pet.vy = 0; pet.vx = 0; pet.ground = true; pet.on = onAt(s);
          squash(1.25, 0.75);
          if (homing && atHome()) {
            // Home: stay a while. The rest left from before the hop may be used up, and decide() would then jump
            // straight off again, often onto the widget next to the nest (WS-26).
            homing = 0;
            pet.next = Math.max(pet.next, (10 + Math.random() * 14) / ctx.settings.speed);
          } else if (homing && --homing) { const h = homeSpot(); jumpTo(h.x, h.y); }   // missed, or home moved: hop again
          if (food) eat();
        }
      } else {
        const s = groundY();
        if (s > pet.y + 2 && !standing()) { pet.ground = false; pet.on = null; }   // the platform moved away
        else { pet.y = s; if (!standing()) pet.on = onAt(s); }                     // follow a platform being dragged
        if (pet.target != null) {
          const d = pet.target - pet.x;
          pet.dir = Math.sign(d) || pet.dir;
          pet.x += pet.dir * Math.min(Math.abs(d), 70 * ctx.settings.speed * dt);
          if (Math.abs(d) < 1) pet.target = null;
        }
      }
      const W = ctx.desktop.size().w;
      if (pet.x < 20 || pet.x > W - 20) { pet.x = Math.max(20, Math.min(W - 20, pet.x)); pet.vx *= -0.5; pet.target = null; }
    }
    // Every visible change costs one paint of the whole layer (~0.9 % of a core each, WS-23), so draw as few
    // frames as look right: a stepped waddle at 8 fps while walking, 30 fps in the air or while carried, and
    // the final pose when Mochi stops. Nothing while standing still.
    const walking = pet.ground && pet.target != null;
    sinceDraw += dt;
    const due = !walking || sinceDraw >= 1 / 8 || settled();
    if (!due) return;
    if (walking) waddle++; else waddle = 0;
    const bob = waddle % 2 ? -3 : 0;
    const tf = `translate(${pet.x.toFixed(1)}px, ${(pet.y + bob).toFixed(1)}px) scaleX(${pet.dir})`;
    if (tf !== lastTf) { el.style.transform = tf; lastTf = tf; sinceDraw = 0; }
    if (settled()) { stopLoop?.(); stopLoop = null; }
  }
  wakeLoop();
  // Decisions and blinking run on a cheap timer while the loop is asleep.
  let blinkT = 3;
  const zzz = el.querySelector('.zzz');
  ctx.every(250, () => {
    if (!settled()) return;
    // Asleep: no decisions (decide() returns at once, so this used to restart the loop on every tick, WS-19), and
    // the "z" just hangs there (no steps: a sleeping Mochi paints nothing).
    if (pet.sleeping) { if (zzz.dataset.z !== '1') zzz.dataset.z = '1'; }
    else if (visit && visitArrived()) return;                    // DS-23: walked up to Orange, now the poke
    else if ((pet.next -= 0.25) <= 0) { decide(); wakeLoop(); }
    if ((blinkT -= 0.25) < 0 && !pet.sleeping) { el.classList.add('blink'); ctx.after(130, () => el.classList.remove('blink')); blinkT = 12 + Math.random() * 12; }   // a blink is 2 full-layer paints: about every 18 s (WS-19)
    if (groundY() !== pet.y) wakeLoop();             // a platform moved or vanished
  });

  // ---------- interaction: click = pet, drag = carry, double click = jump
  let down = null;
  el.addEventListener('pointerdown', (e) => {
    down = { x: e.clientX, y: e.clientY, moved: false };
    wakeLoop();
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener('pointermove', (e) => {
    if (!down) return;
    if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) down.moved = pet.dragged = true;
    if (pet.dragged) { homing = 0; pet.on = null; pet.x = e.clientX; pet.y = Math.max(HEAD, e.clientY + 25); pet.ground = false; pet.vx = pet.vy = 0; pet.target = null; wake(); }
  });
  el.addEventListener('pointerup', () => {
    if (down && !down.moved) {
      wake();
      st.fun = clamp(st.fun + 6);
      ctx.particles.burst({ preset: 'hearts', x: pet.x, y: pet.y - 50 });
      squash(1.15, 0.85);
      if (Math.random() < 0.5 && ctx.settings.talk) ctx.say(['hehe', '♥', 'that tickles!', 'more!'][(Math.random() * 4) | 0], { anchor: el, duration: 1500 });
      save(); renderNest();
    } else if (pet.dragged && ctx.settings.talk) ctx.say('wheee!', { anchor: el, duration: 1000 });
    pet.dragged = false;
    down = null;
  });
  el.addEventListener('dblclick', () => {
    if (!pet.ground) return;
    pet.vy = -Math.min(620, Math.sqrt(2 * G * Math.max(0, pet.y - HEAD)));   // peak stays inside the window
    pet.ground = false; pet.on = null;
    wakeLoop();
  });

  function wake() {
    if (!pet.sleeping) return;
    pet.sleeping = false;
    el.classList.remove('sleep');
    el.setActorState({ state: 'idle' });   // DS-23: the others see it awake again
    renderNest();
  }

  // ---------- care buttons
  // Food waits at home for a few seconds; Mochi eats it only when it actually lands there (WS-3).
  let food = null;
  const atHome = () => { const h = homeSpot(); return pet.ground && Math.abs(pet.y - h.y) < 3 && Math.abs(pet.x - h.x) < 70; };
  function eat() {
    if (!atHome()) return;
    food?.(); food = null;
    st.food = clamp(st.food + 25); save(); renderNest(); ctx.say('nom nom', { anchor: el, duration: 1400 });
  }
  const actions = {
    feed() {
      wake();
      const h = homeSpot();
      ctx.particles.burst({ emoji: '🍎', x: h.x, y: h.y, count: 3, speed: 200, gravity: 800, life: 1, spread: 60, angle: -90 });
      food?.();
      food = ctx.after(6000, () => { food = null; });
      goHome();
    },
    play() {
      wake();
      st.fun = clamp(st.fun + 20); st.energy = clamp(st.energy - 5);
      jumpTo(Math.max(40, Math.min(ctx.desktop.size().w - 40, pet.x + (Math.random() - 0.5) * 500)), floor());
      ctx.after(700, () => ctx.particles.burst({ preset: 'stars', x: pet.x, y: pet.y - 30 }));
      save(); renderNest();
    },
    call() { wake(); goHome(); },
  };
  for (const b of ctx.root.querySelectorAll('[data-a]')) b.onclick = () => actions[b.dataset.a]();
  ctx.menu.add({ icon: '🏠', label: `Call ${ctx.settings.name} home`, action: actions.call });

  // other widgets / scripts:  widgetctl send pet '{"say":"hello"}'
  ctx.on('message', ({ data }) => {
    if (data?.say) ctx.say(String(data.say), { anchor: el, typing: true });
    if (data?.feed) actions.feed();
    if (data?.jump) jumpTo(pet.x, pet.y - 1);
  });
  // Neon skin in Night Cron (or when chosen): a glowing outline instead of the soft blob.
  const applySkin = () => { el.dataset.skin = ctx.settings.look === 'auto' ? (ctx.theme.name === 'night-cron' ? 'neon' : 'classic') : ctx.settings.look; };
  applySkin();
  ctx.on('theme', applySkin);
  ctx.on('settings', () => { applyColor(); applySkin(); renderNest(); el.setActorState({ name: ctx.settings.name }); });
  // Mochi adores fsck and follows it around "helping" (which slows fsck down).
  ctx.every(4000, () => {
    if (pet.sleeping || pet.dragged) return;   // following doesn't depend on "Talks sometimes"; only the chatter does
    if (visit || maybeVisit()) return;          // DS-23: going over to Orange (see "neighbours" below)
    const fsck = ctx.desktop.actors().find((a) => a.role === 'repair' && a.layer === 'back' && a.state !== 'sleep');
    if (!fsck) return;
    const fx = fsck.rect.x + fsck.rect.w / 2;
    if (pet.ground && Math.abs(fx - pet.x) < 300 && Math.random() < 0.5) {
      // Stay on the surface Mochi stands on (porch, nest, another widget), like decide() does: walk to its edge
      // and watch, rather than walking off and falling (WS-26).
      const surf = surfaceOf(pet.y);
      const lo = surf ? surf.x + 14 : 30, hi = surf ? surf.x + surf.w - 14 : ctx.desktop.size().w - 30;
      pet.target = Math.max(lo, Math.min(hi, fx - 40));
      wakeLoop();
      if (ctx.settings.talk && Math.random() < 0.3) ctx.say(['fsck! hi!', 'can I help?', 'ooh, tape!', 'beep boop'][(Math.random() * 4) | 0], { anchor: el, duration: 1600 });
    }
  });

  // ---------- neighbours (DS-23): Orange (DeskSprite's creature, role 'creature') and Mochi, through WS-39 pokes
  // Incoming: pet → hearts, a squash and a purr; greet → a hop and a reply, sometimes a greet back; tag → it squeaks
  // and hops away, then comes back and tags him once (a tag back is never answered); tease → it turns its back;
  // freeze → a short shiver; gift → nom. Outgoing, on the 4 s follow timer: when Orange is awake on the same surface
  // within ~260 px, at most once per 3 min and on 25 % of the ticks, it walks up beside him (60 px, never onto him)
  // and greets or tags him. No new timers or loops: the walk is the usual move loop, the arrival is checked on the
  // 250 ms decision timer, and only while a visit is pending.
  const say = (t, ms = 1600) => ctx.settings.talk && ctx.say(t, { anchor: el, duration: ms });
  const pickOne = (a) => a[(Math.random() * a.length) | 0];
  const center = (a) => a.rect.x + a.rect.w / 2;
  const BUSY = ['sleep', 'fight', 'tearIn', 'holeShow', 'defend', 'giveWay', 'returnBack', 'bedtime'];   // his states that mean "not now"
  let visit = null, lastVisit = Date.now() - 120000;   // the first visit can come a minute after mounting
  const orange = (id) => ctx.desktop.actors().find((a) => (id ? a.id === id : a.role === 'creature'));
  const sameSurface = (a) => Math.abs(a.rect.y + a.rect.h - pet.y) < 40;
  function maybeVisit() {
    if (!pet.ground || Date.now() - lastVisit < 180000 || Math.random() >= 0.25) return false;
    const o = orange();
    if (!o || BUSY.includes(o.state) || o.layer !== 'back' || Math.abs(center(o) - pet.x) > 260 || !sameSurface(o)) return false;
    lastVisit = Date.now();
    visitTo(o, Math.random() < 0.6 ? 'greet' : 'tag');
    return true;
  }
  function visitTo(a, kind, data = {}) {
    const side = Math.sign(pet.x - center(a)) || 1;
    visit = { id: a.id, kind, data, until: Date.now() + 8000 };
    if (!sameSurface(a)) {                                           // a tag back: hop over to his surface
      // DS-23: land on that surface, beside him (not past its end, not onto him); no room there: no visit
      const fy = a.rect.y + a.rect.h, W = ctx.desktop.size().w;
      const ps = platforms.find((r) => Math.abs(r.y - fy) < 6 && center(a) > r.x && center(a) < r.x + r.w);
      const lo = ps ? ps.x + 14 : 30, hi = ps ? ps.x + ps.w - 14 : W - 30;
      const tx = [side, -side].map((sd) => center(a) + sd * 60).find((x) => x >= lo && x <= hi);
      if (tx == null || (!ps && fy < floor() - 6)) { visit = null; return; }
      if (pet.ground) jumpTo(tx, fy); else visit = null;
      return;
    }
    const surf = surfaceOf(pet.y);
    const lo = surf ? surf.x + 14 : 30, hi = surf ? surf.x + surf.w - 14 : ctx.desktop.size().w - 30;
    pet.target = Math.max(lo, Math.min(hi, center(a) + side * 60));
    wakeLoop();
  }
  function visitArrived() {
    if (!settled()) return false;
    const v = visit; visit = null;
    const a = orange(v.id);
    if (!a || Date.now() > v.until || BUSY.includes(a.state) || Math.abs(center(a) - pet.x) > 120 || !sameSurface(a)) return false;
    pet.dir = Math.sign(center(a) - pet.x) || pet.dir;
    lastTf = '';
    wakeLoop();
    const r = ctx.desktop.poke(a.id, { kind: v.kind, ...v.data });
    if (r.ok) {
      squash(1.15, 0.85);
      const name = a.name || 'friend';
      say(v.kind === 'tag' ? pickOne(['tag! ♪', 'you\'re it!', v.data.back ? 'tag back!' : 'boop! tag!']) : pickOne([`hi ${name}!`, 'hello hello!', `${name}! ♥`]));
    }
    return true;
  }
  const hop = (vy) => { if (!pet.ground) return; pet.vy = vy; pet.ground = false; pet.on = null; squash(0.85, 1.15); wakeLoop(); };
  ctx.on('actor-poke', ({ kind, data, from }) => {
    if (pet.dragged) return;
    const fa = from?.actor, fx = fa ? center(fa) : null;
    if (pet.sleeping) { if (kind === 'freeze' || kind === 'tag') wake(); else return; }
    const face = (away = false) => { if (fx != null) { pet.dir = (away ? -1 : 1) * (Math.sign(fx - pet.x) || 1); lastTf = ''; wakeLoop(); } };
    if (kind === 'pet') {
      face();
      st.fun = clamp(st.fun + 4);
      ctx.particles.burst({ preset: 'hearts', x: pet.x, y: pet.y - 50, count: 5, layer: 'back' });
      squash(1.2, 0.8);
      say(pickOne(['purr~', 'prrrr ♥', 'hehe, more']));
    } else if (kind === 'greet') {
      face();
      hop(-300);
      say(pickOne(['hi!', 'hiii ♪', 'oh! hello!']));
      if (!data?.back && fa && Math.random() < 0.4) ctx.after(1400, () => { if (!pet.sleeping) ctx.desktop.poke(fa.id, { kind: 'greet', back: true }); });
    } else if (kind === 'tag') {
      const surf = surfaceOf(pet.y);
      const away = fx != null ? Math.sign(pet.x - fx) || 1 : 1;
      const lo = surf ? surf.x + 20 : 30, hi = surf ? surf.x + surf.w - 20 : ctx.desktop.size().w - 30;
      say(pickOne(['eep!', 'hey!', 'hehe!']), 1200);
      visit = null;
      const x = Math.max(lo, Math.min(hi, pet.x + away * (90 + Math.random() * 60)));
      // no room to flee up here: off the edge, down to the floor
      if (pet.ground) { if (surf && Math.abs(x - pet.x) < 60) jumpTo(Math.max(30, Math.min(ctx.desktop.size().w - 30, pet.x + away * (110 + Math.random() * 50))), floor()); else jumpTo(x, surf ? surf.y : floor()); }
      if (!data?.back && fa) ctx.after(2200 + Math.random() * 1200, () => { const a = orange(fa.id); if (a && !BUSY.includes(a.state) && !pet.sleeping && !pet.dragged) visitTo(a, 'tag', { back: true }); });
    } else if (kind === 'tease') {
      face(true);
      say(pickOne(['hmph.', 'not talking to you.', '…']), 1400);
    } else if (kind === 'freeze') {
      el.classList.add('shiver');
      ctx.after(1500, () => el.classList.remove('shiver'));
      say('b-brr!', 1200);
    } else if (kind === 'gift') {
      face();
      st.food = clamp(st.food + 10); save(); renderNest();
      squash(1.2, 0.8);
      say(pickOne(['nom nom', 'cookie!! ♥', 'nom… thank you!']));
    }
  });

  // ---------- life tick (stats are saved once a minute; load-time decay covers the rest)
  let lifeTicks = 0;
  ctx.every(5000, () => {
    decay(5);
    st.t = now();          // in memory (a remount decays from here); written to disk with the next save
    const h = new Date().getHours();
    const sleepy = st.energy < 15 || ((h >= 23 || h < 7) && Math.random() < 0.1);
    if (sleepy && !pet.sleeping && pet.ground) { pet.sleeping = true; pet.target = null; visit = null; el.classList.add('sleep'); el.setActorState({ state: 'sleep' }); }   // DS-23: state
    if (pet.sleeping && st.energy > 95) wake();
    el.classList.toggle('sad', mood() < 30);
    if (lifeTicks++ % 12 === 0) save();   // first tick, then once a minute
    renderNest();
  });
  renderNest();
  ctx.after(1200, () => ctx.settings.talk && ctx.say(`hi, I'm ${ctx.settings.name}!`, { anchor: el, typing: true }));
}

function clamp(v) { return Math.max(0, Math.min(100, v)); }
