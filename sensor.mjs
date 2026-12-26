import { bench } from './bench.mjs';
import { detect, Memory, title } from './perception.mjs';
import { colors } from './scene.mjs';
const $ = (s) => document.querySelector(s);
const robot = bench($('#image'));
const clock = (t) =>
  [Math.floor(t / 60), Math.floor(t % 60)].map((n) => String(n).padStart(2, '0')).join(':');
const coords = (t) => 'X ' + t.x.toFixed(2) + '  Z ' + t.z.toFixed(2) + ' m';
let memory = new Memory(),
  pan = 0,
  id = null,
  bin = 'A',
  live = false,
  last = -1,
  log = [],
  seen = 0,
  marks = [],
  frames = [],
  baseline = [],
  lastPhase = '',
  active = null;
const rows = new Map();
function record(message) {
  if (live) return;
  log.push({ time: robot.read().time, message });
  const el = document.createElement('div'),
    stamp = document.createElement('time');
  stamp.textContent = clock(log.at(-1).time);
  el.className = 'event';
  el.append(stamp, message);
  $('#events').prepend(el);
  if ($('#events').children.length > 100) $('#events').lastChild.remove();
  $('#unread').textContent = log.length - seen + ' new';
}
function choose(key) {
  id = key;
  render();
}
function act(type, arg) {
  const accepted = robot.act(type, arg);
  if (type === 'shift') return;
  if (accepted) {
    if (type === 'transfer' || type === 'pick') active = arg;
    if (type === 'cancel' || type === 'stop') active = null;
    record(
      type === 'place'
        ? 'Destination · Bin ' + arg
        : type[0].toUpperCase() + type.slice(1) + ' accepted',
    );
  } else record('Rejected · ' + type);
  $('#hint').textContent = accepted ? 'Command accepted' : 'Command rejected · check target and bin';
  render();
}
function grab(type) {
  const target = memory.target(id, robot.read().time);
  if (!target || performance.now() - last > 550) return;
  act(type, { ...target, bin });
}
$('#run').onclick = () => grab('transfer');
$('#pick').onclick = () => grab('pick');
$('#place').onclick = () => act('place', bin);
$('#cancel').onclick = () => act('cancel');
$('#shift').onclick = () => act('shift', id);
$('#stop').onclick = () => act(robot.read().stopped ? 'resume' : 'stop');
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') act('stop');
});
for (const key of ['A', 'B'])
  $('#' + key).onclick = () => {
    bin = key;
    render();
  };
function clearMemory() {
  memory = new Memory();
  id = null;
  log = [];
  marks = [];
  frames = [];
  seen = 0;
  baseline = [];
  lastPhase = '';
  $('#events').replaceChildren();
  $('#unread').textContent = '0 new';
  $('#hint').textContent = '';
  $('input').value = '';
  renderMarks();
}
function mode(value) {
  if (live === value || robot.read().busy) return;
  live = value;
  $('#lab').classList.toggle('live', live);
  $('#live').classList.toggle('active', live);
  $('#spatial').classList.toggle('active', !live);
  clearMemory();
  capture();
}
$('#live').onclick = () => mode(true);
$('#spatial').onclick = () => mode(false);
function aim(button) {
  pan = Number(button.dataset.pan);
  for (const b of document.querySelectorAll('[data-pan]')) b.classList.toggle('active', b === button);
  capture();
}
for (const button of document.querySelectorAll('[data-pan]')) button.onclick = () => aim(button);
$('#reset').onclick = () => {
  robot.reset();
  active = null;
  bin = 'A';
  clearMemory();
  aim($('[data-pan="0"]'));
};
$('#ack').onclick = () => {
  baseline = Array.from(memory.tracks.values(), (t) => ({ ...t }));
  seen = log.length;
  $('#unread').textContent = '0 new';
  for (const row of $('#events').children) row.classList.add('seen');
  render();
};
$('#export').onclick = () => {
  const data = {
    source: 'RGB 01',
    frame: 'table',
    units: 'metres, seconds',
    frames,
    marks,
    log,
    baseline,
  };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }));
  a.download = 'camera-session.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
};
$('form').onsubmit = (e) => {
  e.preventDefault();
  const target = memory.target(id, robot.read().time);
  if (!target || live || performance.now() - last > 550) return;
  const name = $('input').value.trim() || title(id) + ' ' + (marks.length + 1);
  marks.unshift({ ...target, name });
  $('input').value = '';
  record('Marked ' + name);
  renderMarks();
  render();
};
function renderMarks() {
  $('#count').textContent = marks.length;
  $('#marks').replaceChildren();
  if (!marks.length)
    $('#marks').innerHTML =
      '<p class="empty">Mark a visible cube to keep its location after it leaves the frame.</p>';
  for (const m of marks) {
    const row = document.createElement('div'),
      info = document.createElement('div'),
      stamp = document.createElement('small');
    row.className = 'mark';
    info.textContent = m.name;
    stamp.textContent = clock(m.time) + ' · ' + coords(m);
    info.append(stamp);
    const hover = document.createElement('button'),
      forget = document.createElement('button');
    hover.textContent = 'Hover';
    hover.onclick = () => act('move', { x: m.x, z: m.z });
    forget.textContent = '×';
    forget.setAttribute('aria-label', 'Forget ' + m.name);
    forget.onclick = () => {
      marks.splice(marks.indexOf(m), 1);
      renderMarks();
      render();
    };
    row.append(info, hover, forget);
    $('#marks').append(row);
  }
}
function trackRow(key) {
  const button = document.createElement('button'),
    tag = document.createElement('button');
  button.style.setProperty('--color', colors[key]);
  button.dataset.track = key;
  button.innerHTML =
    '<span class="cube"></span><span>' + title(key) + '<small></small></span><span class="age"></span>';
  tag.className = 'tag';
  tag.textContent = title(key);
  tag.style.setProperty('--color', colors[key]);
  button.onclick = tag.onclick = () => choose(key);
  $('#tracks').append(button);
  $('#image').append(tag);
  const row = { button, tag };
  rows.set(key, row);
  return row;
}
function render() {
  const { time, held, stopped, busy, tool, phase } = robot.read();
  $('#spatial').disabled = $('#live').disabled = busy;
  $('#phase').textContent = stopped ? 'Stopped' : phase;
  $('#clock').textContent = clock(time);
  $('#holding').textContent = held ? 'Holding ' + title(held) : 'Gripper open';
  $('#pose').textContent = coords(tool);
  if (phase !== lastPhase) {
    if (lastPhase) record(phase);
    lastPhase = phase;
  }
  const tracks = [...memory.tracks.values()];
  const now = tracks.filter((t) => t.visible);
  $('#visible').textContent = now.length + ' visible';
  for (const [key, row] of rows) {
    if (!memory.tracks.has(key)) {
      row.button.remove();
      row.tag.remove();
      rows.delete(key);
    }
  }
  let map =
    '<rect x="-164" y="-99" width="328" height="198" fill="none" stroke="#bac9db" stroke-dasharray="5 4"/>';
  const footprint = [
    [0, 0],
    [800, 0],
    [800, 450],
    [0, 450],
  ].map(([u, v]) => robot.project(u, v, 0));
  if (footprint.every(Boolean))
    map +=
      '<polygon points="' +
      footprint.map((p) => [p.x * 100, p.z * 100].join(',')).join(' ') +
      '" fill="#2859e90b" stroke="#8daae2" stroke-width="2"/>';
  for (const t of tracks) {
    const { button, tag } = rows.get(t.id) || trackRow(t.id);
    const age = Math.floor(time - t.time);
    button.classList.toggle('active', t.id === id);
    button.querySelector('small').textContent = live ? 'In frame' : coords(t);
    const status = button.querySelector('.age');
    status.textContent = t.visible
      ? t.stable > 1
        ? 'Visible'
        : 'Acquiring'
      : held === t.id
        ? 'Held'
        : 'Last seen ' + age + 's';
    status.classList.toggle('fresh', t.visible);
    tag.hidden = live || !t.visible;
    tag.classList.toggle('chosen', t.id === id);
    tag.style.left = Math.max(10, Math.min(90, t.u / 8)) + '%';
    tag.style.top = t.v / 4.5 + '%';
    const c = colors[t.id];
    map +=
      '<circle cx="' +
      100 * t.x +
      '" cy="' +
      100 * t.z +
      '" r="8" stroke="' +
      c +
      '" stroke-width="3" fill="' +
      (t.visible ? c : 'none') +
      '" stroke-dasharray="' +
      (t.visible ? 'none' : '5 3') +
      '"/>';
  }
  for (const m of marks)
    map +=
      '<path transform="translate(' +
      100 * m.x +
      ' ' +
      100 * m.z +
      ')" d="M-12 0h24 M0 -12v24" stroke="#1e3050" stroke-width="3"/>';
  $('#map').innerHTML = live ? '' : map;
  const changes = [];
  for (const old of baseline) {
    const t = memory.tracks.get(old.id);
    if (!t) continue;
    const d = Math.hypot(old.x - t.x, old.z - t.z);
    if (!t.visible && old.visible) changes.push(title(t.id) + ' out of sight');
    else if (t.visible && d > 0.055) changes.push(title(t.id) + ' moved ' + Math.round(100 * d) + ' cm');
    else if (t.visible && !old.visible) changes.push(title(t.id) + ' back in view');
  }
  $('#digest').hidden = !changes.length;
  $('#digest').textContent = changes.join(' · ');
  const fresh = memory.target(id, time);
  $('#stop').textContent = stopped ? 'Clear stop' : 'Stop';
  $('#pick').disabled = $('#run').disabled = stopped || busy || !!held || !fresh;
  $('#save').disabled = !fresh;
  $('#place').disabled = stopped || (!busy && !held) || /^(Releasing|Retreating|Moving)/.test(phase);
  $('#place').textContent = busy ? 'Redirect' : 'Place';
  $('#cancel').disabled = !busy || stopped;
  $('#shift').disabled = stopped || !id || id === held;
  for (const el of document.querySelectorAll('.mark button:first-of-type'))
    el.disabled = busy || stopped;
  for (const key of ['A', 'B']) $('#' + key).classList.toggle('active', bin === key);
}
function capture() {
  const { time, held, busy, phase } = robot.read();
  const detections = detect(robot.capture(pan), robot.project);
  for (const message of memory.update(detections, time, pan, held)) record(message);
  if (live) for (const [key, t] of memory.tracks) if (!t.visible) memory.tracks.delete(key);
  if (!id || !memory.tracks.has(id))
    id = memory.tracks.has('red') ? 'red' : memory.tracks.keys().next().value;
  if (active && !busy && !held) {
    record('Grasp missed · reacquire before retrying');
    $('#hint').textContent = 'Grasp missed · check camera';
  }
  if (!busy || held) active = null;
  if (active) {
    const t = memory.tracks.get(active.id);
    if (t?.visible && Math.hypot(t.x - active.x, t.z - active.z) > 0.08) {
      act('cancel');
      record('Target moved · pick cancelled');
    }
  }
  if (!live) {
    frames.push({ time, pan, held, phase, detections: detections.filter((d) => d.id !== held) });
    if (frames.length > 3000) frames.shift();
  }
  last = performance.now();
  render();
}
let previous = performance.now();
function tick(now) {
  robot.step(Math.min(0.12, (now - previous) / 1000));
  previous = now;
  if (now - last >= 95) capture();
  requestAnimationFrame(tick);
}
clearMemory();
capture();
requestAnimationFrame(tick);
