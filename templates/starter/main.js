// {{name}}: a starter widget made by `widgetctl new`. Change anything; save and it hot-reloads.
// Guide: https://github.com/NGdev2/WidgetSystem/blob/main/docs/WRITING_WIDGETS.md
//
// Why there is no animation loop or timer here: every DOM change makes the whole widget layer repaint,
// and every paint per second costs about 1 % of a core across the processes. A widget that sits still should
// cost nothing, so this one renders at mount and then only when something happens (a click, a setting).

export function mount(ctx) {
  let count = ctx.storage.get('count', 0);   // per instance, saved to disk, survives restarts and hot reload

  // Kit classes (ws-btn, ws-big, ws-seg) and theme variables (style.css) make it fit every theme.
  ctx.root.innerHTML = `
    <div class="starter">
      <output class="count ws-big"></output>
      <div class="ws-seg"></div>
      <div class="row">
        <button class="ws-btn primary" data-act="add">+1</button>
        <button class="ws-btn" data-act="reset">Reset</button>
      </div>
    </div>`;
  const countEl = ctx.root.querySelector('.count');
  const seg = ctx.root.querySelector('.ws-seg');

  const goal = () => Math.max(2, Math.round(ctx.settings.goal) || 10);

  function render() {
    const n = goal();
    if (seg.children.length !== n) seg.innerHTML = '<i></i>'.repeat(n);
    // Write only what changed: even setting the same text again costs a repaint.
    if (countEl.textContent !== String(count)) countEl.textContent = String(count);
    const lit = count % n;
    [...seg.children].forEach((el, i) => { if (el.classList.contains('on') !== i < lit) el.classList.toggle('on', i < lit); });
  }

  // Listeners on your own elements go away with them on remount; for ctx events (settings, resize, key...) use ctx.on().
  ctx.root.addEventListener('click', (e) => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (!act) return;
    count = act === 'add' ? count + 1 : 0;
    ctx.storage.set('count', count);
    render();
    if (act === 'add' && count % goal() === 0) ctx.particles.burst({ preset: 'confetti', count: 24 });   // from the frame's centre
  });

  ctx.on('settings', render);   // the user changed "Confetti every" in the settings dialog
  ctx.menu.add({ icon: '↺', label: 'Reset counter', action: () => { count = 0; ctx.storage.set('count', 0); render(); } });
  render();
}
