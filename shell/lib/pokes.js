// Actor pokes (WS-39): one widget's creature acts on another's ("Orange freezes fsck", "Mochi tags Orange").
// The host only routes and limits: the poke goes to the widget that owns the target actor, which decides
// what to do (it may ignore it). These rules are pure (no DOM), so tests/test_pokes.py runs them in node.

export const POKE = {
  pairGapMs: 2000,          // one poking instance → one target actor: at least 2 s apart…
  pairPerMin: 6,            // …and at most 6 per minute
  freezeMin: 300, freezeMax: 8000, freezeDefault: 3000,   // freeze.ms is clamped to this range
  freezeCooldownMs: 20000,  // a target can't be frozen again until 20 s after its last freeze ended
  maxBytes: 1024,           // the data, as JSON
};
export const KNOWN_KINDS = ['freeze', 'pet', 'greet', 'tease', 'tag'];   // others are delivered as they are
const KIND = /^[a-z][a-z0-9-]{0,23}$/;

/**
 * find(actorId)   → {owner, ...} (owner: the instance that owns it, with .id) or null
 * visible(target) → is the target on screen
 * hidden()        → are widgets hidden
 * deliver(owner, payload) → emit `actor-poke` to that one instance
 * fromActor(inst) → the poker's own actor ({id, name, role, kind, layer, rect}) or null
 */
export function createPokes({ find, visible, hidden, deliver, fromActor = () => null, now = () => Date.now() }) {
  const pairs = new Map();        // "instance>actor" -> [times in the last minute]
  const frozenUntil = new Map();  // actor -> when its last freeze ends

  let lastPrune = -Infinity;
  function prune(t) {
    if (pairs.size < 256 || t - lastPrune < 5000) return;   // at most every 5 s: thousands of live pairs don't cost a scan per poke
    lastPrune = t;
    for (const [k, list] of pairs) if (!list.length || t - list[list.length - 1] > 60000) pairs.delete(k);
    for (const [k, until] of frozenUntil) if (t - until > POKE.freezeCooldownMs) frozenUntil.delete(k);
  }

  function poke(from, actorId, spec) {
    if (hidden()) return { rejected: 'hidden' };
    const id = String(actorId ?? '');
    const target = find(id);
    if (!target) return { rejected: 'unknown' };
    if (target.owner.id === from.id) return { rejected: 'self' };
    if (!spec || typeof spec !== 'object') return { rejected: 'kind' };
    const kind = String(spec.kind ?? '');
    if (!KIND.test(kind)) return { rejected: 'kind' };
    let data;
    try {
      const { kind: _k, ...rest } = spec;
      const json = JSON.stringify(rest);
      if (new TextEncoder().encode(json).length > POKE.maxBytes) return { rejected: 'too-big' };
      data = JSON.parse(json);
    } catch { return { rejected: 'too-big' }; }   // cycles, BigInt: not plain data
    if (!data || typeof data !== 'object' || Array.isArray(data)) return { rejected: 'data' };   // a toJSON can turn it into anything
    if (!visible(target)) return { rejected: 'offscreen' };

    const t = now(), key = from.id + '>' + id;
    const list = (pairs.get(key) || []).filter((x) => t - x < 60000);
    if ((list.length && t - list[list.length - 1] < POKE.pairGapMs) || list.length >= POKE.pairPerMin) return { rejected: 'rate' };
    if (kind === 'freeze') {
      if (t < (frozenUntil.get(id) ?? -Infinity) + POKE.freezeCooldownMs) return { rejected: 'rate' };
      const ms = Number(data.ms);
      data.ms = Number.isFinite(ms) && data.ms !== null && data.ms !== '' ? Math.round(Math.min(POKE.freezeMax, Math.max(POKE.freezeMin, ms))) : POKE.freezeDefault;
      frozenUntil.set(id, t + data.ms);
    }
    list.push(t);
    pairs.set(key, list);
    prune(t);
    deliver(target.owner, { actor: id, kind, data, from: { id: from.id, widget: from.widget, actor: fromActor(from) } });
    return { ok: true, kind, data };
  }

  return { poke };
}
