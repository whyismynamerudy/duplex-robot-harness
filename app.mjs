import { Simulation } from './simulation.mjs';
import { workspace, colors } from './scene.mjs';
const $ = (s) => document.querySelector(s);
const icons = {
  camera: 'M3 6h12v12H3z M15 10l6-4v12l-6-4',
  arm: 'M3 21h14M6 21l3-7-4-7 5-4 7 5M13 21l-1-8-4-6M17 8l3-1 2 3-4 4-3-2z',
  fit: 'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6',
  layers: 'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  tag: 'M3 3h9l10 10-9 9L3 12zM8 7v1',
  reset: 'M3 4v6h6M3 10a9 9 0 1 1 2 8',
  play: 'M6 4l13 8-13 8z',
  stop: 'M5 5h14v14H5z',
  shift: 'M3 7h17l-4-4M21 17H4l4 4',
  pin: 'M12 22S4 14 4 10a8 8 0 1 1 16 0c0 4-8 12-8 12M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  move: 'M12 2v20M2 12h20M9 5l3-3 3 3M19 9l3 3-3 3M9 19l3 3 3-3M5 9l-3 3 3 3',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
};
function icon(el, k) {
  el.insertAdjacentHTML(
    'afterbegin',
    '<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="' +
      (['stop', 'play'].includes(k) ? 'currentColor' : 'none') +
      '"><path d="' +
      icons[k] +
      '"/></svg>',
  );
}
document.querySelectorAll('[data-icon]').forEach((el) => icon(el, el.dataset.icon));
const clock = (t) =>
  [Math.floor(t / 60), Math.floor(t % 60)].map((x) => String(x).padStart(2, '0')).join(':');
const coords = (p) => 'X ' + p.x.toFixed(2) + '  Z ' + p.z.toFixed(2) + ' m';
let sim = new Simulation(),
  object = 'red',
  bin = 'A',
  selected = 'red',
  labels = true,
  seen = 0,
  logged = -1,
  marks = [],
  history = [],
  samples = [],
  pending = null;
let baseline;
function snapshot() {
  return { time: sim.time, held: sim.held, objects: sim.objects.map((o) => ({ ...o })) };
}
function summarize() {
  const changes = [];
  for (const old of baseline.objects) {
    const current = find(old.id);
    const distance = Math.hypot(old.x - current.x, old.z - current.z);
    if (sim.held === old.id) {
      if (baseline.held !== old.id || distance > 0.01) changes.push(old.name + ' in gripper');
    } else if (distance > 0.01 || baseline.held === old.id) {
      const bin = sim.bins.find(
        (b) => Math.max(Math.abs(b.x - current.x), Math.abs(b.z - current.z)) < 0.27,
      );
      changes.push(
        old.name + (bin ? ' in ' + bin.name : ' moved ' + Math.round(distance * 100) + ' cm'),
      );
    }
  }
  const el = $('#digest');
  el.hidden = !changes.length;
  el.textContent = 'Since ' + clock(baseline.time) + ' · ' + changes.join(' · ');
}
let lastEvent,
  dirty = true,
  timer,
  lastMode = '',
  lastMarkState = '',
  camera = 'Orbit';
const view = workspace($('#stage'), sim, select);
view.controls.addEventListener('change', () => (dirty = true));
new ResizeObserver(() => (dirty = true)).observe($('#stage'));
const find = (id) => [...sim.objects, ...sim.bins].find((o) => o.id === id);
const point = () => find(selected) || selected;
const event = (message, kind = 'memory') => sim.events.push({ time: sim.time, message, kind });
function notice(s) {
  clearTimeout(timer);
  $('#notice').textContent = s;
  $('#notice').hidden = false;
  timer = setTimeout(() => ($('#notice').hidden = true), 3000);
}
function select(id) {
  selected = id;
  if (sim.objects.some((o) => o.id === id)) object = id;
  if (sim.bins.some((o) => o.id === id)) bin = id;
  dirty = true;
  refresh();
}
for (const o of [...sim.objects, ...sim.bins]) {
  const block = sim.objects.includes(o),
    el = document.createElement('button');
  el.style.setProperty('--color', colors[o.id]);
  el.dataset.id = o.id;
  el.innerHTML = (block ? '<span class="cube"></span>' : '<i></i>') + o.name;
  el.onclick = () => select(o.id);
  $(block ? '#objects' : '#bins').append(el);
}
function command(type, arg) {
  const ok = sim.command(type, arg);
  history.push({ time: sim.time, type, arg, ok });
  if (!ok) notice(sim.events.at(-1)?.message || 'Command rejected');
  else $('#notice').hidden = true;
  dirty = true;
  refresh();
}
$('#run').onclick = () => command('transfer', { object, bin });
$('#pick').onclick = () => command('pick', object);
$('#place').onclick = () => command('place', bin);
$('#cancel').onclick = () => command('cancel');
$('#shift').onclick = () => command('shift', object);
$('#move').onclick = () => command('move', { x: point().x, z: point().z });
$('#stop').onclick = () => command(sim.stopped ? 'resume' : 'stop');
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !sim.stopped) command('stop');
});
$('#labels').onclick = (e) => {
  labels = !labels;
  e.currentTarget.classList.toggle('active', labels);
  e.currentTarget.setAttribute('aria-pressed', labels);
  dirty = true;
};
for (const el of document.querySelectorAll('#views button'))
  el.onclick = () => {
    $('#views .active').classList.remove('active');
    el.classList.add('active');
    camera = el.textContent;
    view.view(camera);
    dirty = true;
  };
$('#fit').onclick = () => {
  view.view(camera);
  dirty = true;
};
$('#reset').onclick = () => {
  const stopped = sim.stopped;
  sim = new Simulation();
  if (stopped) sim.command('stop');
  marks = [];
  history = [];
  samples = [];
  seen = 0;
  logged = -1;
  lastMarkState = '';
  bin = 'A';
  $('#notice').hidden = true;
  $('#dismiss').click();
  start();
  select('red');
  renderMarks();
};
$('#ack').onclick = () => {
  baseline = snapshot();
  seen = sim.events.length;
  logged = -1;
  refresh();
};
$('#export').onclick = () => {
  const blob = new Blob(
    [
      JSON.stringify(
        {
          frame: 'table',
          units: 'metres, seconds',
          baseline,
          marks,
          history,
          samples,
          events: sim.events,
        },
        null,
        2,
      ),
    ],
    { type: 'application/json' },
  );
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'duplex-session.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
};
$('#save').onclick = () => {
  const p = point();
  pending = { x: p.x, z: p.z, ref: p.id, frame: 'table', time: sim.time };
  $('form').hidden = false;
  $('input').value = p.name || 'Waypoint ' + (marks.length + 1);
  $('input').focus();
  $('input').select();
};
$('#dismiss').onclick = () => {
  $('form').hidden = true;
  pending = null;
};
$('form').onsubmit = (e) => {
  e.preventDefault();
  const name = $('input').value.trim();
  if (!pending || !name) return;
  marks.unshift({ ...pending, name });
  event('Marked ' + name + ' · ' + coords(pending));
  $('#dismiss').click();
  renderMarks();
  refresh();
};
function moved(m) {
  const o = find(m.ref);
  return o && (Math.hypot(m.x - o.x, m.z - o.z) > 0.01 || sim.held === m.ref);
}
function renderMarks() {
  $('#marks').replaceChildren();
  $('#count').textContent = marks.length;
  if (!marks.length)
    $('#marks').innerHTML =
      '<p class="empty">Select an object or click the table, then mark its location for later.</p>';
  marks.forEach((m) => {
    const div = document.createElement('div');
    div.className = 'mark';
    const recall = document.createElement('button'),
      del = document.createElement('button'),
      small = document.createElement('small');
    recall.textContent = m.name + (moved(m) ? ' · Moved' : '');
    small.textContent = clock(m.time) + ' · ' + coords(m);
    recall.append(small);
    recall.onclick = () => select({ ...m, name: m.name + ' · Mark' });
    del.className = 'icon';
    del.textContent = '×';
    del.setAttribute('aria-label', 'Forget ' + m.name);
    del.onclick = () => {
      marks.splice(marks.indexOf(m), 1);
      event('Forgot ' + m.name);
      renderMarks();
    };
    div.append(recall, del);
    $('#marks').append(div);
  });
}
function refresh() {
  const busy = !!sim.target,
    blocked = sim.stopped,
    mode = [sim.phase, sim.held, blocked, busy].join();
  if (mode !== lastMode) {
    lastMode = mode;
    dirty = true;
    $('#phase').textContent = blocked ? 'Stopped' : sim.phase;
    $('#holding').textContent = sim.held ? 'Holding ' + find(sim.held).name : 'Gripper open';
    $('#stop').textContent = blocked ? 'Clear stop' : 'Stop';
    icon($('#stop'), blocked ? 'play' : 'stop');
    $('#stop').classList.toggle('halted', blocked);
    $('#pick').disabled = $('#run').disabled = blocked || busy || !!sim.held;
    $('#cancel').disabled = blocked || !busy;
    $('#place').disabled =
      blocked || (!busy && !sim.held) || /^(Releasing|Retreating|Moving)/.test(sim.phase);
    $('#place').textContent = busy ? 'Redirect' : 'Place';
    $('#move').disabled = blocked || busy;
    $('#shift').disabled = blocked;
  }
  if (dirty || busy) {
    const t = sim.tool;
    $('#pose').textContent =
      'X ' + t.x.toFixed(2) + '  Y ' + t.y.toFixed(2) + '  Z ' + t.z.toFixed(2) + ' m';
    $('#selected').textContent = point().name || 'Table point';
    $('#coords').textContent = coords(point());
    for (const el of document.querySelectorAll('[data-id]')) {
      const active = [object, bin].includes(el.dataset.id);
      el.classList.toggle('active', active);
      el.setAttribute('aria-pressed', active);
    }
  }
  const status = marks.map((m) => !!moved(m)).join();
  if (status !== lastMarkState) {
    lastMarkState = status;
    renderMarks();
  }
  if (logged === sim.events.length && lastEvent === sim.events.at(-1)) return;
  if (logged === sim.events.length) seen = Math.max(0, seen - 1);
  lastEvent = sim.events.at(-1);
  logged = sim.events.length;
  $('#unread').textContent = logged - seen + ' new';
  $('#ack').disabled = seen === logged;
  summarize();
  const log = $('#events');
  log.replaceChildren();
  sim.events
    .slice(-100)
    .reverse()
    .forEach(({ time, message }, i) => {
      const row = document.createElement('div');
      row.className = 'event' + (logged - i <= seen ? ' seen' : '');
      const stamp = document.createElement('time');
      stamp.textContent = clock(time);
      row.append(stamp, message);
      log.append(row);
    });
  log.scrollTop = 0;
}
function start() {
  baseline = snapshot();
  if (!sim.events.length) event('Tabletop ready · 3 cubes and 2 bins tracked', 'scene');
  renderMarks();
  refresh();
}
start();
let prev = performance.now(),
  acc = 0;
function frame(now) {
  acc += Math.min(0.15, (now - prev) / 1000);
  prev = now;
  if (sim.target) dirty = true;
  while (acc >= 0.01) {
    sim.step(0.01);
    acc -= 0.01;
  }
  if (!samples.length || sim.time - samples.at(-1).time >= 0.1) {
    summarize();
    samples.push({
      time: sim.time,
      tool: { ...sim.tool },
      held: sim.held,
      phase: sim.phase,
      objects: sim.objects.map(({ id, x, z }) => ({ id, x, z })),
    });
    if (samples.length > 6000) samples.shift();
  }
  if ($('#clock').textContent !== clock(sim.time)) $('#clock').textContent = clock(sim.time);
  refresh();
  if (dirty) {
    view.draw(sim, selected, labels);
    dirty = false;
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
