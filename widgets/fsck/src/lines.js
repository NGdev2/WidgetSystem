// fsck speaks in log lines. Each group is a shuffle bag: no line repeats until the bag is empty.
export const LINES = {
  boot: ['[ OK ] Started fsck.service.', 'Mount count reached. Scheduled check.', 'Who woke me? Oh. inotify. Of course.', '$ fsck -y /dev/desk'],
  patrol: ['/dev/desk: clean.', 'Walking the free list.', 'Superblock\'s fine. You look tired.', 'Everything\'s fine. Suspiciously fine.', '{name}: clean.', '{name}: 0 errors.'],
  proud: ['I run before your desktop even mounts.', 'I don\'t break things. I make them exit 0.', 'Scheduled by cron. Trusted by root. Well, in spirit.', 'Every boot, I\'m first in.'],
  grumpy: ['Who tore the panel? …I know who tore the panel.', 'Third hole today. Filing a ticket. Against you.', 'You break, I fix. Some of us have jobs.', 'man 8 fsck. It\'s short. Unlike my patience.'],
  sad: ['0 errors. Again. Am I even needed?', 'A repair daemon with nothing to repair is just… a process.', 'Nobody defragments anymore.', 'exit 0… exit 0… exit 0…'],
  sleepy: ['sleep 900', 'Next run in {next}. Don\'t break anything.', 'SIGSTOP… zz'],
  working: ['Patching… 40%… 60%…', 'Hold still, panel.', 'Industrial-grade tape.', 'Relinking orphaned pixels.'],
  done: ['EXIT 0.', 'Fixed. Logged. You\'re welcome.', '[ OK ] /dev/sheet0 repaired.'],
  occupied: ['Occupied. I\'ll wait.', 'Out of the hole, please.', 'After you.'],
  interrupted: ['Unhand me, I\'m mid-transaction!', 'I was at 87%!', 'Replaying journal… resuming.', 'I\'m in D state. Uninterruptible. Mostly.'],
  thrown: ['Segmentation fault!', 'Core dumped. Rebooting.', 'Unplanned unmount.'],
  click: ['Not in my job description.', 'Positive feedback logged.', 'I\'m working. Technically.', 'Pong.'],
  spam: ['429. Too many requests.'],
  crack: ['Screen glass, again. Who\'s fighting on my desktop?', 'Sealing crack. Glass is not a feature.'],
  orphan: ['Orphan found: {label}. Moving to lost+found.', 'Relinking {label} to lost+found.'],
  error: ['{label}', 'A widget crashed. I have a wrench and opinions.'],
  declined: ['Restart declined. Logged.', 'Fine. It stays broken. Logged.'],
  noAnswer: ['No answer. Leaving it for now; I\'ll ask again next run.', 'Nobody home. Ticket stays open.'],
  restarted: ['Restarted. EXIT 0.', 'Back up. Nobody saw anything.'],
  cpuHot: ['Load average {load}. Who forked?', 'CPU at {cpu}%. Fanning the hot one.'],
  heat: ['{temp}°C. I\'m sweating, and I don\'t even have pores.'],
  memFull: ['Memory at {mem}%. Swapping, don\'t look.'],
  battery: ['Battery {bat}%. Power-save. I walk slower out of respect.'],
  aligned: ['{name}: aligned with {other}. ✓', 'Edges line up. Beautiful. Logged.'],
  misaligned: ['{name}: off by {px}px. Logged.', 'Off by {px}px. I\'m not saying anything. Logged.'],
  free: ['{name}: free placement. Bold.'],
  morning: ['Overnight: {errors} errors. Yesterday: {fixed} fixed. Uptime {uptime}.'],
  mochi: ['Mochi: 0 errors. As always.', 'Hello, Mochi. Don\'t chew the tape.'],
  // WS-40: travel, freeze
  reboot: ['Faster to reboot.', 'Teleporting. Don\'t tell physics.', 'Walking is for userspace.'],
  spring: ['boing.', 'mount -o bounce', 'Spring-loaded. Like my temper.'],
  sizeUp: ['Δy = {dy} px. Fine.', 'Calculating trajectory…', 'Up there. Of course it\'s up there.', 'Measure twice, jump once.'],
  frozen: ['kernel: fsck: frozen (thermal event)', 'SIGSTOP… brrr.', 'T state. Temperature: also T.', 'Who put me in /dev/freezer?'],
  shiver: ['b-b-brrr…', 'Journal… frozen…', 'core temp: −40', 'fs… fs… fsck.'],
  thaw: ['Thawed. Logged. Against you.', 'SIGCONT. Where was I? Right. The hole.', 'Defrosted. Resuming. Grumpily.', 'Ice: removed. Patience: also removed.'],
  iceClick: ['Thanks. Unfreezing.', 'Ice cleared. You\'re alright.'],
  // pokes from other creatures (WS-39)
  pet: ['Positive feedback logged.', '…thanks. Logged.', 'Affection received. 0 errors.'],
  greet: ['Hello. PID acknowledged.', 'Hi. Busy. Hi.', 'Handshake complete.'],
  tease: ['Noted. In the log. Forever.', 'Rude. Logged.', 'I have root. Remember that.'],
  tag: ['Not in my job description.', 'Tag? I don\'t do tags. I do inodes.'],
  // DS-22: Orange defends his hole
  shooed: ['Okay! Okay. Backing off. Logged.', 'Hey! I have a ticket!', 'Fine. Two meters. Logged.', 'Assaulting a daemon. Noted.'],
  shooBack: ['…and we\'re back.', 'Nice try. Still my job.', 'Ticket says: fix. So: fix.'],
  argue: ['It has a ticket number. It\'s a hole.', 'Feature requests go through the tracker.', 'Squatter\'s rights don\'t apply to /dev/sheet0.', 'Windows have glass. This has edges.'],
  argueLast: ['Logged.', 'Agreed: it\'s a hole.', 'Bureaucrat and proud.', 'EXIT 0. Eventually.'],
  // DS-23: Orange (DeskSprite's creature) waves, heckles, gets scanned
  orangeHi: ['Hello, {name}. Touch nothing.', 'PID {name}: acknowledged.', 'Morning. Don\'t tear anything.', '{name}. I\'m watching your inodes.'],
  teasedWork: ['I\'m in D state. Uninterruptible.', 'Spot noted. Spot ignored.', 'Feedback received: wontfix.', 'You tear, I tape. That\'s the deal.'],
  suspect: ['PID {name}: suspicious.', 'Scanning {name}… one known tear on record.', '{name}: unsigned binary. Logged.', 'Checking {name} for loose pixels.'],
  suspectGone: ['…and he\'s gone. Suspicious.', 'Moving target. Logged anyway.'],
};

const bags = new Map();
export function line(group, vars = {}) {
  const all = LINES[group] || [group];
  let bag = bags.get(group);
  if (!bag || !bag.length) { bag = [...all].sort(() => Math.random() - 0.5); bags.set(group, bag); }
  return bag.pop().replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : '?'));
}
