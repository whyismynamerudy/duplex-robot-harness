import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Simulation, HOVER_Y, GRASP_Y } from './simulation.mjs';

const DT = 1 / 60;

function run(sim, seconds) {
  for (let i = 0; i < Math.round(seconds / DT); i++) sim.step(DT);
}

function runUntil(sim, predicate, maxSeconds = 20) {
  const start = sim.time;
  while (!predicate(sim)) {
    if (sim.time - start > maxSeconds) assert.fail(`timed out in phase "${sim.phase}"`);
    sim.step(DT);
  }
  return sim.time - start;
}

const idle = (sim) => sim.phase === 'Idle';
const obj = (sim, id) => sim.objects.find((o) => o.id === id);
const bin = (sim, id) => sim.bins.find((b) => b.id === id);
const kinds = (sim, kind) => sim.events.filter((e) => e.kind === kind);
const near = (a, b, tol = 1e-6) => Math.abs(a - b) <= tol;

function assertInBin(sim, objectId, binId) {
  const o = obj(sim, objectId);
  const b = bin(sim, binId);
  assert.ok(near(o.x, b.x, 0.01) && near(o.z, b.z, 0.01), `${objectId} should rest in bin ${binId}`);
}

test('initial state matches the scene contract', () => {
  const sim = new Simulation();
  assert.equal(sim.time, 0);
  assert.deepEqual(
    sim.objects.map((o) => [o.id, o.x, o.z]),
    [
      ['red', -0.75, 0.45],
      ['blue', 0.06, 0.35],
      ['amber', 0.45, -0.52],
    ],
  );
  assert.deepEqual(
    sim.bins.map((b) => [b.id, b.x, b.z]),
    [
      ['A', 1.12, -0.44],
      ['B', 1.12, 0.42],
    ],
  );
  assert.deepEqual(sim.tool, { x: -0.18, y: 0.65, z: 0.14 });
  assert.equal(sim.held, null);
  assert.equal(sim.phase, 'Idle');
  assert.equal(sim.stopped, false);
  assert.equal(sim.target, null);
  assert.ok(sim.objects.every((o) => typeof o.name === 'string'));
});

test('step advances time and ignores bad dt', () => {
  const sim = new Simulation();
  sim.step(0.5);
  sim.step(-1);
  sim.step(NaN);
  assert.ok(near(sim.time, 0.5, 1e-9));
  assert.deepEqual(sim.tool, { x: -0.18, y: 0.65, z: 0.14 });
});

test('pick grasps the object, verifies, and lifts to hover', () => {
  const sim = new Simulation();
  assert.equal(sim.command('pick', 'blue'), true);
  assert.match(sim.phase, /Approaching Blue cube/);
  assert.ok(sim.target);
  runUntil(sim, idle);
  assert.equal(sim.held, 'blue');
  assert.ok(near(sim.tool.y, HOVER_Y));
  assert.ok(near(obj(sim, 'blue').x, sim.tool.x) && near(obj(sim, 'blue').z, sim.tool.z));
  assert.ok(kinds(sim, 'verify').some((e) => /holding Blue cube/.test(e.message)));
  assert.equal(sim.target, null);
});

test('tool reaches grasp height at the object before grasping', () => {
  const sim = new Simulation();
  sim.command('pick', 'red');
  runUntil(sim, (s) => /Grasping/.test(s.phase));
  assert.ok(near(sim.tool.y, GRASP_Y));
  assert.ok(near(sim.tool.x, -0.75) && near(sim.tool.z, 0.45));
  assert.equal(sim.held, null);
});

test('transfers take 4-7 seconds and end verified in the bin', () => {
  for (const [object, binId] of [
    ['red', 'A'],
    ['red', 'B'],
    ['blue', 'A'],
    ['blue', 'B'],
    ['amber', 'A'],
    ['amber', 'B'],
  ]) {
    const sim = new Simulation();
    assert.equal(sim.command('transfer', { object, bin: binId }), true);
    const seconds = runUntil(sim, idle);
    assert.ok(seconds >= 4 && seconds <= 7, `${object}->${binId} took ${seconds.toFixed(2)}s`);
    assert.equal(sim.held, null);
    assertInBin(sim, object, binId);
    assert.ok(kinds(sim, 'verify').some((e) => e.message.includes(`is in Bin ${binId}`)));
    assert.ok(kinds(sim, 'done').some((e) => /Transfer complete/.test(e.message)));
  }
});

test('motion is smooth: per-step displacement is bounded and ramps from rest', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'red', bin: 'A' });
  let prev = { ...sim.tool };
  let first = null;
  let max = 0;
  while (sim.phase !== 'Idle') {
    sim.step(DT);
    const d = Math.hypot(sim.tool.x - prev.x, sim.tool.y - prev.y, sim.tool.z - prev.z);
    first ??= d;
    max = Math.max(max, d);
    prev = { ...sim.tool };
  }
  assert.ok(max <= 1.1 * DT + 1e-9);
  assert.ok(first < max / 4);
});

test('place redirects mid-carry and mid-lowering', () => {
  const carry = new Simulation();
  carry.command('transfer', { object: 'blue', bin: 'A' });
  runUntil(carry, (s) => /Carrying/.test(s.phase));
  run(carry, 0.3);
  assert.equal(carry.command('place', 'B'), true);
  assert.match(carry.phase, /Bin B/);
  runUntil(carry, idle);
  assertInBin(carry, 'blue', 'B');
  assert.equal(kinds(carry, 'redirect').length, 1);

  const lower = new Simulation();
  lower.command('transfer', { object: 'blue', bin: 'A' });
  runUntil(lower, (s) => /Lowering/.test(s.phase));
  run(lower, 0.15);
  assert.equal(lower.command('place', 'B'), true);
  // Must rise straight up out of bin A before travelling.
  assert.ok(near(lower.target.x, lower.tool.x) && near(lower.target.y, HOVER_Y));
  runUntil(lower, idle);
  assertInBin(lower, 'blue', 'B');
});

test('place redirects a transfer that is still picking, and chains onto a pick', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'red', bin: 'A' });
  run(sim, 0.2);
  assert.equal(sim.command('place', 'B'), true);
  assert.equal(sim.command('place', 'B'), false);
  runUntil(sim, idle);
  assertInBin(sim, 'red', 'B');

  const chained = new Simulation();
  chained.command('pick', 'amber');
  run(chained, 0.2);
  assert.equal(chained.command('place', 'A'), true);
  runUntil(chained, idle);
  assert.equal(chained.held, null);
  assertInBin(chained, 'amber', 'A');
});

test('place after a standalone pick, and rejections', () => {
  const sim = new Simulation();
  assert.equal(sim.command('place', 'A'), false, 'nothing held');
  sim.command('pick', 'red');
  runUntil(sim, idle);
  assert.equal(sim.command('place', 'Z'), false);
  assert.equal(sim.command('pick', 'blue'), false, 'hand is full');
  assert.equal(sim.command('transfer', { object: 'blue', bin: 'A' }), false, 'hand is full');
  assert.equal(sim.command('place', 'A'), true);
  runUntil(sim, (s) => /Releasing/.test(s.phase));
  assert.equal(sim.command('place', 'B'), false, 'too late to redirect');
  assert.equal(sim.command('move', { x: 0, z: 0 }), false, 'gripper actuating');
  runUntil(sim, idle);
  assertInBin(sim, 'red', 'A');
  assert.ok(kinds(sim, 'done').some((e) => /Place complete/.test(e.message)));
});

test('occupied bins are rejected for transfer, place and redirect', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'red', bin: 'A' });
  runUntil(sim, idle);
  assert.equal(sim.command('transfer', { object: 'red', bin: 'A' }), false, 'already there');
  assert.equal(sim.command('transfer', { object: 'blue', bin: 'A' }), false);
  assert.match(sim.events.at(-1).message, /occupied by Red cube/);
  assert.equal(sim.events.at(-1).kind, 'reject');
  assert.equal(sim.phase, 'Idle');

  assert.equal(sim.command('transfer', { object: 'blue', bin: 'B' }), true);
  runUntil(sim, (s) => /Carrying/.test(s.phase));
  assert.equal(sim.command('place', 'A'), false, 'redirect into occupied bin');
  assert.match(sim.phase, /Bin B/);
  runUntil(sim, idle);
  assertInBin(sim, 'blue', 'B');

  sim.command('pick', 'amber');
  runUntil(sim, idle);
  assert.equal(sim.command('place', 'A'), false);
  assert.equal(sim.command('place', 'B'), false);
  assert.equal(sim.held, 'amber');
});

test('an object can be picked back out of a bin, freeing it', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'red', bin: 'A' });
  runUntil(sim, idle);
  assert.equal(sim.command('transfer', { object: 'red', bin: 'B' }), true);
  runUntil(sim, idle);
  assertInBin(sim, 'red', 'B');
  assert.equal(sim.command('transfer', { object: 'blue', bin: 'A' }), true);
});

test('stop discards pending release and blocks all motion until a new goal', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'blue', bin: 'B' });
  runUntil(sim, (s) => s.phase.startsWith('Releasing'));
  const frozen = { ...sim.tool };
  assert.ok(sim.command('stop'));
  assert.ok(sim.command('stop'));
  assert.equal(sim.target, null);
  assert.equal(sim.command('place', 'A'), false);
  run(sim, 2);
  assert.ok(sim.command('resume'));
  run(sim, 2);
  assert.deepEqual(sim.tool, frozen);
  assert.equal(sim.held, 'blue');
  assert.ok(sim.command('place', 'A'));
  runUntil(sim, idle);
  assertInBin(sim, 'blue', 'A');
});

test('idle stop cannot queue commands or be cleared by cancel', () => {
  const sim = new Simulation();
  assert.ok(sim.command('stop'));
  assert.equal(sim.command('pick', 'red'), false);
  assert.equal(sim.command('cancel'), false);
  assert.ok(sim.stopped);
  sim.command('resume');
  run(sim, 5);
  assert.equal(sim.held, null);
  assert.equal(sim.command('move', { x: 1.6, z: 1 }), false);
});

test('cancel drops the task, keeps a held object, and allows a later place', () => {
  const sim = new Simulation();
  assert.equal(sim.command('cancel'), false, 'nothing to cancel');
  sim.command('transfer', { object: 'amber', bin: 'B' });
  runUntil(sim, (s) => /Carrying/.test(s.phase));
  run(sim, 0.2);
  assert.equal(sim.command('cancel'), true);
  assert.equal(sim.phase, 'Idle');
  assert.equal(sim.target, null);
  assert.equal(sim.held, 'amber');
  const frozen = { ...sim.tool };
  run(sim, 1);
  assert.deepEqual(sim.tool, frozen);
  assert.match(kinds(sim, 'cancel')[0].message, /still holding Amber cube/);

  assert.equal(sim.command('place', 'A'), true);
  runUntil(sim, idle);
  assertInBin(sim, 'amber', 'A');
});

test('cancel before grasp leaves the object untouched', () => {
  const sim = new Simulation();
  sim.command('pick', 'red');
  runUntil(sim, (s) => /Descending/.test(s.phase));
  sim.command('cancel');
  run(sim, 1);
  assert.equal(sim.held, null);
  assert.deepEqual([obj(sim, 'red').x, obj(sim, 'red').z], [-0.75, 0.45]);
});

test('shift makes the pick target stale and the robot re-approaches', () => {
  for (const stage of [/Approaching/, /Descending/, /Grasping/]) {
    const sim = new Simulation();
    sim.command('transfer', { object: 'blue', bin: 'A' });
    runUntil(sim, (s) => stage.test(s.phase));
    run(sim, 0.1);
    assert.equal(sim.command('shift', 'blue'), true);
    const moved = { x: obj(sim, 'blue').x, z: obj(sim, 'blue').z };
    assert.notDeepEqual(moved, { x: 0.06, z: 0.35 });
    assert.equal(kinds(sim, 'disturbance').length, 1);
    assert.ok(kinds(sim, 'warn').some((e) => /stale/.test(e.message)));
    assert.match(sim.phase, /Approaching Blue cube/);

    runUntil(sim, (s) => s.held === 'blue');
    assert.ok(near(sim.tool.x, moved.x, 1e-3) && near(sim.tool.z, moved.z, 1e-3));
    runUntil(sim, idle);
    assertInBin(sim, 'blue', 'A');
  }
});

test('shift of an untargeted object raises no stale warning; invalid shifts are rejected', () => {
  const sim = new Simulation();
  sim.command('pick', 'blue');
  run(sim, 0.2);
  assert.equal(sim.command('shift', 'red'), true);
  assert.equal(kinds(sim, 'warn').length, 0);
  assert.equal(sim.command('shift', 'green'), false);
  runUntil(sim, idle);
  assert.equal(sim.command('shift', 'blue'), false, 'held');
  sim.command('place', 'A');
  runUntil(sim, idle);
  assert.equal(sim.command('shift', 'blue'), false, 'inside a bin');
});

test('repeated shifts stay on the open table away from other cubes', () => {
  const sim = new Simulation();
  for (let i = 0; i < 12; i++) {
    const id = ['red', 'blue', 'amber'][i % 3];
    sim.command('shift', id);
    for (const o of sim.objects) {
      assert.ok(o.x >= -1.65 && o.x <= 0.8 && Math.abs(o.z) <= 1);
      for (const other of sim.objects) {
        if (other !== o) assert.ok(Math.hypot(o.x - other.x, o.z - other.z) >= 0.13);
      }
    }
  }
});

test('move hovers over a point, carries a held object, and validates input', () => {
  const sim = new Simulation();
  assert.equal(sim.command('move', { x: 0.3, z: -0.2 }), true);
  runUntil(sim, idle);
  assert.ok(near(sim.tool.x, 0.3) && near(sim.tool.y, HOVER_Y) && near(sim.tool.z, -0.2));
  assert.equal(sim.command('move', { x: 5, z: 0 }), false);
  assert.equal(sim.command('move', 'red'), false);
  assert.equal(sim.command('move', { x: 0 }), false);

  sim.command('pick', 'blue');
  runUntil(sim, idle);
  sim.command('move', { x: -0.4, z: 0.6 });
  runUntil(sim, idle);
  assert.equal(sim.held, 'blue');
  assert.ok(near(obj(sim, 'blue').x, -0.4) && near(obj(sim, 'blue').z, 0.6));
});

test('a new pick pre-empts an unfinished one', () => {
  const sim = new Simulation();
  sim.command('pick', 'red');
  run(sim, 0.3);
  assert.equal(sim.command('pick', 'blue'), true);
  runUntil(sim, idle);
  assert.equal(sim.held, 'blue');
  assert.deepEqual([obj(sim, 'red').x, obj(sim, 'red').z], [-0.75, 0.45]);
});

test('invalid commands return false and log a reject event', () => {
  const sim = new Simulation();
  const before = sim.events.length;
  assert.equal(sim.command('dance'), false);
  assert.equal(sim.command('pick', 'green'), false);
  assert.equal(sim.command('pick'), false);
  assert.equal(sim.command('transfer', { object: 'red', bin: 'C' }), false);
  assert.equal(sim.command('transfer', 'red'), false);
  assert.equal(sim.command(), false);
  assert.equal(sim.events.length, before + 6);
  assert.ok(sim.events.slice(before).every((e) => e.kind === 'reject'));
  assert.equal(sim.phase, 'Idle');
});

test('events are ordered oldest first with time, message and kind', () => {
  const sim = new Simulation();
  sim.command('transfer', { object: 'blue', bin: 'B' });
  runUntil(sim, idle);
  assert.ok(sim.events.length >= 4);
  for (let i = 0; i < sim.events.length; i++) {
    const e = sim.events[i];
    assert.equal(typeof e.time, 'number');
    assert.equal(typeof e.message, 'string');
    assert.equal(typeof e.kind, 'string');
    if (i) assert.ok(e.time >= sim.events[i - 1].time);
  }
  assert.deepEqual(
    sim.events.map((e) => e.kind),
    ['info', 'command', 'verify', 'verify', 'done'],
  );
});
