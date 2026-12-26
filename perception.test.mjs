import test from 'node:test';
import assert from 'node:assert/strict';
import { detect, Memory } from './perception.mjs';
import { Simulation } from './simulation.mjs';
function image(x, y, size = 20) {
  const data = new Uint8ClampedArray(64 * 64 * 4);
  for (let j = y; j < y + size; j++)
    for (let i = x; i < x + size; i++) data.set([220, 42, 31, 255], 4 * (j * 64 + i));
  return { width: 64, height: 64, data };
}
test('uses image coordinates and calibration, rejects noise and clipped regions', () => {
  const project = (u, v) => ({ x: u / 100, z: v / 100 });
  assert.deepEqual(detect(image(10, 20), project), [
    { id: 'red', x: 0.2, z: 0.3, u: 20, v: 30, pixels: 400 },
  ]);
  assert.deepEqual(detect(image(0, 20), project), []);
  assert.deepEqual(detect(image(10, 20, 4), project), []);
});
test('loss freezes the last measurement and prevents dispatch, then two observations re-arm', () => {
  const m = new Memory(),
    a = { id: 'red', x: 0, z: 0 };
  m.update([a], 0, 0);
  assert.equal(m.target('red', 0), null);
  m.update([a], 0.1, 0);
  assert.ok(m.target('red', 0.2));
  assert.equal(m.target('red', 0.6), null);
  m.update([], 1, 1.85);
  m.update([{ ...a, x: 0.7 }], 0.5, 0);
  assert.equal(m.tracks.get('red').x, 0);
  assert.equal(m.tracks.get('red').time, 0.1);
  assert.equal(m.target('red', 1), null);
  assert.match(m.update([{ ...a, x: 0.3 }], 3, 0)[0], /moved 30 cm/);
  assert.equal(m.target('red', 3), null);
  m.update([{ ...a, x: 0.3 }], 3.1, 0);
  assert.equal(m.target('red', 3.1).x, 0.3);
  m.update([{ ...a, x: 1 }], 3.2, 0, 'red');
  assert.equal(m.target('red', 3.2), null);
  assert.equal(m.tracks.get('red').x, 0.3);
});
test('the arm aims at the observation and cannot home in on a hidden shift', () => {
  const s = new Simulation();
  assert.ok(s.observedPick('red', { x: -0.74, z: 0.45 }, 'A'));
  assert.equal(s.target.x, -0.74);
  s.command('shift', 'red');
  assert.equal(s.target.x, -0.74);
  s.step(8);
  assert.equal(s.held, null);
  assert.match(s.events.at(-1).message, /missed/);
});
