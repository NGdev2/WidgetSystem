#!/usr/bin/env python3
"""WS-39: the host-side rules of actor pokes (shell/lib/pokes.js): routing, rate limits, the freeze clamp.

The module is pure JavaScript, so the cases run in node (skipped when node isn't installed). Time is a fake
clock, so the rate limits are exact.

    python3 tests/test_pokes.py        (or: python3 -m unittest discover -s tests)
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")

# Three instances: A pokes, B owns actor "b:fsck:0", C owns "c:pet:0". Each case returns a JSON-able result.
HARNESS = r"""
import { createPokes, POKE, KNOWN_KINDS } from './pokes.mjs';
const out = {};
function world() {
  const w = { t: 1e6, hidden: false, onScreen: new Set(['b:fsck:0', 'c:pet:0', 'a:me:0']), got: [] };
  const inst = { a: { id: 'a' }, b: { id: 'b' }, c: { id: 'c' } };
  const owners = { 'b:fsck:0': inst.b, 'c:pet:0': inst.c, 'a:me:0': inst.a };
  w.p = createPokes({
    find: (id) => (owners[id] ? { owner: owners[id], id } : null),
    visible: (t) => w.onScreen.has(t.id),
    hidden: () => w.hidden,
    deliver: (owner, payload) => w.got.push({ to: owner.id, payload }),
    fromActor: (from) => (from.id === 'a' ? { id: 'a:me:0', name: 'Orange' } : null),
    now: () => w.t,
  });
  w.A = { id: 'a', widget: 'desksprite' };
  w.C = { id: 'c', widget: 'pet' };
  return w;
}
const cases = {
  routing() {
    const w = world();
    const r = w.p.poke(w.A, 'b:fsck:0', { kind: 'greet', words: 'hi' });
    return { r, got: w.got };
  },
  unknownKind() {
    const w = world();
    return { r: w.p.poke(w.A, 'c:pet:0', { kind: 'high-five', side: 'left' }), got: w.got };
  },
  rejects() {
    const w = world();
    const r = {
      unknownActor: w.p.poke(w.A, 'nope:x:0', { kind: 'pet' }),
      self: w.p.poke(w.A, 'a:me:0', { kind: 'pet' }),
      badKind: w.p.poke(w.A, 'b:fsck:0', { kind: 'Freeze!' }),
      noKind: w.p.poke(w.A, 'b:fsck:0', {}),
      noSpec: w.p.poke(w.A, 'b:fsck:0', null),
      tooBig: w.p.poke(w.A, 'b:fsck:0', { kind: 'pet', blob: 'x'.repeat(2000) }),
    };
    const cyc = { kind: 'pet' }; cyc.self = cyc;
    r.cycle = w.p.poke(w.A, 'b:fsck:0', cyc);
    w.t += 10000; r.toJsonString = w.p.poke(w.A, 'b:fsck:0', { kind: 'freeze', toJSON: () => 'cold' });
    w.t += 10000; r.toJsonArray = w.p.poke(w.A, 'c:pet:0', { kind: 'pet', toJSON: () => [1, 2] });
    w.t += 10000; r.multiByte = w.p.poke(w.A, 'c:pet:0', { kind: 'pet', s: 'é'.repeat(600) });
    w.onScreen.delete('b:fsck:0');
    r.offscreen = w.p.poke(w.A, 'b:fsck:0', { kind: 'pet' });
    w.onScreen.add('b:fsck:0');
    w.hidden = true;
    r.hidden = w.p.poke(w.A, 'b:fsck:0', { kind: 'pet' });
    return { r, delivered: w.got.length };
  },
  rate() {
    const w = world();
    const seq = [];
    const at = (dt, who, actor, kind = 'pet') => { w.t += dt; seq.push(w.p.poke(who, actor, { kind }).ok ? 'ok' : 'rate'); };
    at(0, w.A, 'b:fsck:0');            // ok
    at(1000, w.A, 'b:fsck:0');         // 1 s later: rate
    at(0, w.A, 'c:pet:0');             // another target: ok
    at(0, w.C, 'b:fsck:0');            // another poker: ok
    at(1000, w.A, 'b:fsck:0');         // 2 s after the first: ok
    for (let i = 0; i < 6; i++) at(2000, w.A, 'b:fsck:0');   // 3rd..6th ok, then the per-minute cap
    w.t += 60000;
    at(0, w.A, 'b:fsck:0');            // a minute later: ok again
    return { seq, deliveredToB: w.got.filter((g) => g.to === 'b').length };
  },
  freeze() {
    const w = world();
    const ms = [];
    const f = (who, spec, dt = 0) => { w.t += dt; const r = w.p.poke(who, 'b:fsck:0', { kind: 'freeze', ...spec }); ms.push(r.ok ? r.data.ms : r.rejected); };
    f(w.A, { ms: 60000 });                 // clamped to 8000
    f(w.C, { ms: 2000 }, 3000);            // still frozen (another poker): rate
    f(w.C, { ms: 2000 }, 8000 + 19000 - 3000);   // 19 s after the thaw: rate
    f(w.C, { ms: 10 }, 1000);              // 20 s after: ok, clamped up to 300
    f(w.A, {}, 20300 + 1);                 // default 3000
    f(w.C, { ms: 'soon' }, 23001);         // not a number: default
    return { ms, delivered: w.got.map((g) => g.payload.data.ms) };
  },
  constants() { return { POKE, KNOWN_KINDS }; },
};
for (const [k, fn] of Object.entries(cases)) out[k] = fn();
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "node is not installed")
class PokeRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="ws-test-pokes-") as d:
            # node treats a .js file outside a "type: module" package as CommonJS: copy it as .mjs
            shutil.copy(REPO / "shell" / "lib" / "pokes.js", Path(d) / "pokes.mjs")
            (Path(d) / "run.mjs").write_text(HARNESS)
            res = subprocess.run([NODE, str(Path(d) / "run.mjs")], capture_output=True, text=True, timeout=30)
        if res.returncode:
            raise AssertionError(res.stderr)
        cls.out = json.loads(res.stdout)

    def test_poke_reaches_only_the_target_widget(self):
        o = self.out["routing"]
        self.assertEqual(o["r"], {"ok": True, "kind": "greet", "data": {"words": "hi"}})
        self.assertEqual(len(o["got"]), 1)
        self.assertEqual(o["got"][0]["to"], "b")
        self.assertEqual(o["got"][0]["payload"], {"actor": "b:fsck:0", "kind": "greet", "data": {"words": "hi"},
                                                  "from": {"id": "a", "widget": "desksprite",
                                                           "actor": {"id": "a:me:0", "name": "Orange"}}})

    def test_unknown_kinds_are_delivered(self):
        o = self.out["unknownKind"]
        self.assertTrue(o["r"]["ok"])
        self.assertEqual([(g["to"], g["payload"]["kind"], g["payload"]["data"]) for g in o["got"]],
                         [("c", "high-five", {"side": "left"})])

    def test_rejections(self):
        o = self.out["rejects"]
        self.assertEqual({k: v.get("rejected") for k, v in o["r"].items()}, {
            "unknownActor": "unknown", "self": "self", "badKind": "kind", "noKind": "kind", "noSpec": "kind",
            "tooBig": "too-big", "cycle": "too-big", "toJsonString": "data", "toJsonArray": "data",
            "multiByte": "too-big", "offscreen": "offscreen", "hidden": "hidden"})
        self.assertEqual(o["delivered"], 0)

    def test_rate_limit_per_pair(self):
        o = self.out["rate"]
        self.assertEqual(o["seq"], ["ok", "rate", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "rate", "rate", "ok"])
        self.assertEqual(o["deliveredToB"], 8)   # A: 6 + the one a minute later, C: 1

    def test_freeze_is_clamped_and_cooled_down(self):
        o = self.out["freeze"]
        self.assertEqual(o["ms"], [8000, "rate", "rate", 300, 3000, 3000])
        self.assertEqual(o["delivered"], [8000, 300, 3000, 3000])

    def test_documented_constants(self):
        c = self.out["constants"]
        self.assertEqual((c["POKE"]["freezeMin"], c["POKE"]["freezeMax"], c["POKE"]["freezeDefault"]), (300, 8000, 3000))
        self.assertEqual((c["POKE"]["pairGapMs"], c["POKE"]["pairPerMin"], c["POKE"]["freezeCooldownMs"]), (2000, 6, 20000))
        self.assertEqual(c["KNOWN_KINDS"], ["freeze", "pet", "greet", "tease", "tag"])


class RuntimeWiring(unittest.TestCase):
    def test_runtime_exposes_poke_and_emits_actor_poke(self):
        src = (REPO / "shell" / "runtime.js").read_text()
        self.assertIn("import { createPokes } from './lib/pokes.js';", src)
        self.assertIn("poke: (actorId, spec) => pokes.poke(", src)
        self.assertIn("owner.emit('actor-poke', payload)", src)


if __name__ == "__main__":
    unittest.main()
