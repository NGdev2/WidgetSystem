// Floor probe for tools/perf: changes one element of a known size at a known rate, nothing else.
//   static            nothing changes (reference)
//   box               a size×size div flips its background colour every tick (DOM repaint of that area)
//   canvas            a size×size canvas is redrawn every tick
//   fullcanvas        a full-screen canvas: clearRect(all) + a 20×20 fillRect every tick (how DeskSprite paints)
//   fullcanvas-dirty  the same full-screen canvas, but only the 20×20 area is cleared and redrawn
//   move              a size×size div moves 1 px (transform) every tick
//   raf-empty         an animation-frame loop (ctx.raf, 60 fps cap) that changes nothing
export function mount(ctx) {
  const s = ctx.settings;
  const mode = s.mode, size = +s.size || 20, fps = +s.fps || 10, X = +s.x, Y = +s.y;
  ctx.root.innerHTML = `<div style="font:11px monospace;color:#8a8;padding:4px">floor ${mode} ${mode === 'static' || mode === 'raf-empty' ? '' : size + 'px@' + fps}</div>`;
  const ov = ctx.overlay.create({ className: 'pf' });
  let tick = null, k = 0;
  const color = () => ((k ^= 1) ? '#ff3b30' : '#34c759');
  if (mode === 'box' || mode === 'move') {
    ov.style.transform = `translate(${X}px, ${Y}px)`;
    ov.innerHTML = `<div style="width:${size}px;height:${size}px;background:#ff3b30"></div>`;
    const el = ov.firstChild;
    tick = mode === 'box' ? () => { el.style.background = color(); }
      : () => { k = (k + 1) % 40; el.style.transform = `translateX(${k}px)`; };
  } else if (mode === 'canvas') {
    ov.style.transform = `translate(${X}px, ${Y}px)`;
    ov.innerHTML = `<canvas width="${size}" height="${size}"></canvas>`;
    const g = ov.firstChild.getContext('2d');
    tick = () => { g.fillStyle = color(); g.fillRect(0, 0, size, size); };
  } else if (mode === 'fullcanvas' || mode === 'fullcanvas-dirty') {
    const W = innerWidth, H = innerHeight;
    ov.innerHTML = `<canvas width="${W}" height="${H}" style="width:${W}px;height:${H}px"></canvas>`;
    const g = ov.firstChild.getContext('2d');
    tick = mode === 'fullcanvas'
      ? () => { g.clearRect(0, 0, W, H); g.fillStyle = color(); g.fillRect(X, Y, 20, 20); }
      : () => { g.clearRect(X, Y, 20, 20); g.fillStyle = color(); g.fillRect(X, Y, 20, 20); };
  }
  // Runs only while widgets are shown: the harness's phase B (hidden) is then truly still.
  let stop = null;
  const start = () => { stop = mode === 'raf-empty' ? ctx.raf(() => {}) : tick ? ctx.every(1000 / fps, tick) : null; };
  ctx.on('visibility', ({ visible }) => { stop?.(); stop = null; if (visible) start(); });
  start();
}
