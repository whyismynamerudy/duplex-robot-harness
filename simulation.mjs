// Deterministic tabletop pick-and-place simulation. No rendering, no I/O.
// Coordinates: x right, y up (0 = tabletop), z toward the camera.

export const TABLE = { minX: -1.65, maxX: 1.65, minZ: -1, maxZ: 1 };
export const ROBOT_BASE = { x: -0.55, z: -0.48 };
export const CUBE_SIDE = 0.13;
export const BIN_SIZE = 0.54;
export const HOVER_Y = 0.45;
export const GRASP_Y = 0.065;

const VMAX = 1.1; // scene units / s
const ACCEL = 4; // scene units / s^2
const DWELL = 0.25; // s, gripper open/close
const SUBSTEP = 1 / 60;
const EPS = 1e-3;
const MAX_EVENTS = 500;

// Stages in which the gripper is actuating; tasks cannot be swapped out here.
const DWELL_STAGES = new Set(['grasp', 'release']);
// Stages of a pick/transfer/place in which the destination bin can still change.
const REDIRECTABLE = new Set(['approach', 'descend', 'grasp', 'lift', 'carry', 'lower']);
// Stages in which a moved object invalidates the pick target.
const PRE_GRASP = new Set(['approach', 'descend', 'grasp']);

const SHIFT_OFFSETS = [
  [0.22, 0.12],
  [-0.2, 0.15],
  [0.18, -0.2],
  [-0.22, -0.14],
];

export class Simulation {
  constructor() {
    this.time = 0;
    this.objects = [
      { id: 'red', name: 'Red cube', x: -0.75, z: 0.45 },
      { id: 'blue', name: 'Blue cube', x: 0.06, z: 0.35 },
      { id: 'amber', name: 'Amber cube', x: 0.45, z: -0.52 },
    ];
    this.bins = [
      { id: 'A', name: 'Bin A', x: 1.12, z: -0.44 },
      { id: 'B', name: 'Bin B', x: 1.12, z: 0.42 },
    ];
    this.tool = { x: -0.18, y: 0.65, z: 0.14 };
    this.held = null;
    this.phase = 'Idle';
    this.stopped = false;
    this.target = null;
    this.events = [];

    this._task = null;
    this._speed = 0;
    this._wpKey = '';
    this._shiftCount = 0;
    this._event('Simulation ready', 'info');
  }

  step(dtSeconds) {
    if (!Number.isFinite(dtSeconds) || dtSeconds <= 0) return;
    let remaining = dtSeconds;
    while (remaining > 1e-9) {
      const h = Math.min(remaining, SUBSTEP);
      remaining -= h;
      this.time += h;
      if (!this.stopped && this._task) this._advance(h);
    }
    this._sync();
  }

  command(type, id) {
    if (this.stopped && type !== 'resume' && type !== 'stop') {
      return this._reject('Stopped: clear stop before giving a new command');
    }
    let ok;
    switch (typeof type === 'string' ? type.toLowerCase() : type) {
      case 'pick':
        ok = this._pick(id);
        break;
      case 'place':
        ok = this._place(id);
        break;
      case 'move':
        ok = this._move(id);
        break;
      case 'transfer':
        ok = this._transfer(id);
        break;
      case 'stop':
        ok = this._stop();
        break;
      case 'resume':
        ok = this._resume();
        break;
      case 'cancel':
        ok = this._cancel();
        break;
      case 'shift':
        ok = this._shift(id);
        break;
      default:
        ok = this._reject(`Unknown command "${String(type)}"`);
    }
    this._sync();
    return ok;
  }

  // Sensor clients supply a measured target. Ground truth is used for
  // contact verification only, never to correct the measured approach.
  observedPick(id, at, bin = null) {
    if (
      !Number.isFinite(at?.x) ||
      !Number.isFinite(at?.z) ||
      Math.abs(at.x) > 1.65 ||
      Math.abs(at.z) > 1 ||
      Math.hypot(at.x - ROBOT_BASE.x, at.z - ROBOT_BASE.z) > 2.17
    )
      return this._reject('Invalid observed point');
    const ok = bin ? this.command('transfer', { object: id, bin }) : this.command('pick', id);
    if (ok && this._task.stage === 'approach') {
      this._task.observed = true;
      this._task.at = { x: at.x, z: at.z };
      this._sync();
    }
    return ok;
  }

  // ---- commands -----------------------------------------------------------

  _pick(objectId) {
    const obj = this._object(objectId);
    if (!obj) return this._reject(`Pick rejected: unknown object "${String(objectId)}"`);
    if (this.held === obj.id) return this._reject(`Pick rejected: already holding ${obj.name}`);
    if (this.held) {
      return this._reject(`Pick rejected: holding ${this._object(this.held).name}; place it first`);
    }
    if (this._busyActuating()) return this._reject('Pick rejected: gripper is actuating');
    this._start(
      { kind: 'pick', objectId: obj.id, binId: null, stage: 'approach', at: { x: obj.x, z: obj.z } },
      `Pick ${obj.name}`,
    );
    return true;
  }

  _place(binId) {
    const bin = this._bin(binId);
    if (!bin) return this._reject(`Place rejected: unknown bin "${String(binId)}"`);
    const t = this._task;

    if (t && t.stage === 'release') {
      return this._reject(`Place rejected: already releasing into ${this._bin(t.binId).name}`);
    }
    if (t && t.objectId && t.kind !== 'move' && REDIRECTABLE.has(t.stage)) {
      const obj = this._object(t.objectId);
      if (t.binId === bin.id) return this._reject(`Place rejected: already heading to ${bin.name}`);
      const blocker = this._occupant(bin, obj.id);
      if (blocker) return this._reject(`Place rejected: ${bin.name} is occupied by ${blocker.name}`);
      if (this.held !== obj.id && this._binOf(obj) === bin) {
        return this._reject(`Place rejected: ${obj.name} is already in ${bin.name}`);
      }
      if (t.binId) {
        this._event(`Redirected ${obj.name} from ${this._bin(t.binId).name} to ${bin.name}`, 'redirect');
      } else {
        this._event(`Place queued: ${obj.name} to ${bin.name} after pick`, 'command');
      }
      t.binId = bin.id;
      if (t.kind === 'pick') t.kind = 'transfer';
      if (t.stage === 'lower') t.stage = 'carry'; // rises out of the old bin first
      return true;
    }

    if (!this.held) return this._reject('Place rejected: nothing is held');
    const obj = this._object(this.held);
    const blocker = this._occupant(bin, obj.id);
    if (blocker) return this._reject(`Place rejected: ${bin.name} is occupied by ${blocker.name}`);
    this._start(
      { kind: 'place', objectId: obj.id, binId: bin.id, stage: 'carry' },
      `Place ${obj.name} in ${bin.name}`,
    );
    return true;
  }

  _move(point) {
    const x = point?.x;
    const z = point?.z;
    if (!Number.isFinite(x) || !Number.isFinite(z)) {
      return this._reject('Move rejected: needs a point {x, z}');
    }
    if (x < TABLE.minX || x > TABLE.maxX || z < TABLE.minZ || z > TABLE.maxZ) {
      return this._reject(`Move rejected: (${fmt(x)}, ${fmt(z)}) is off the table`);
    }
    const radius = Math.hypot(x - ROBOT_BASE.x, z - ROBOT_BASE.z);
    if (radius < 0.28 || radius > 2.17) return this._reject('Move rejected: outside arm reach');
    if (this._busyActuating()) return this._reject('Move rejected: gripper is actuating');
    this._start(
      { kind: 'move', objectId: this.held, binId: null, stage: 'hover', x, z },
      `Move to hover (${fmt(x)}, ${fmt(z)})`,
    );
    return true;
  }

  _transfer(spec) {
    const obj = this._object(spec?.object ?? spec?.objectId);
    const bin = this._bin(spec?.bin ?? spec?.binId);
    if (!obj) return this._reject('Transfer rejected: unknown object');
    if (!bin) return this._reject('Transfer rejected: unknown bin');
    if (this.held === obj.id) return this._place(bin.id);
    if (this.held) {
      return this._reject(`Transfer rejected: holding ${this._object(this.held).name}; place it first`);
    }
    if (this._busyActuating()) return this._reject('Transfer rejected: gripper is actuating');
    if (this._binOf(obj) === bin) {
      return this._reject(`Transfer rejected: ${obj.name} is already in ${bin.name}`);
    }
    const blocker = this._occupant(bin, obj.id);
    if (blocker) return this._reject(`Transfer rejected: ${bin.name} is occupied by ${blocker.name}`);
    this._start(
      {
        kind: 'transfer',
        objectId: obj.id,
        binId: bin.id,
        stage: 'approach',
        at: { x: obj.x, z: obj.z },
      },
      `Transfer ${obj.name} to ${bin.name}`,
    );
    return true;
  }

  // Drop all pending motion on stop, including any unfinished release.
  _stop() {
    if (!this.stopped) {
      this.stopped = true;
      this._speed = 0;
      this._event(this._task ? `Stopped during: ${this._phaseText()}` : 'Stopped', 'stop');
      this._task = null;
    }
    return true;
  }

  _resume() {
    if (!this.stopped) return this._reject('Resume rejected: not stopped');
    this.stopped = false;
    this._event('Stop cleared. Awaiting a new command.', 'resume');
    return true;
  }

  _cancel() {
    if (!this._task) return this._reject('Cancel rejected: no active task');
    const what = this._task.label;
    this._task = null;
    this._speed = 0;
    const holding = this.held ? `; still holding ${this._object(this.held).name}` : '';
    this._event(`Cancelled: ${what}${holding}`, 'cancel');
    return true;
  }

  // External disturbance: something nudges an object on the table.
  _shift(objectId) {
    const obj = this._object(objectId);
    if (!obj) return this._reject(`Shift rejected: unknown object "${String(objectId)}"`);
    if (this.held === obj.id) return this._reject(`Shift rejected: ${obj.name} is held`);
    if (this._binOf(obj)) return this._reject(`Shift rejected: ${obj.name} is inside a bin`);

    let spot = null;
    for (let i = 0; i < SHIFT_OFFSETS.length && !spot; i++) {
      const [dx, dz] = SHIFT_OFFSETS[(this._shiftCount + i) % SHIFT_OFFSETS.length];
      const c = { x: round(obj.x + dx), z: round(obj.z + dz) };
      if (this._freeSpot(c, obj.id)) spot = c;
    }
    if (!spot) return this._reject(`Shift rejected: no free spot near ${obj.name}`);
    this._shiftCount++;
    obj.x = spot.x;
    obj.z = spot.z;
    this._event(`${obj.name} shifted to (${fmt(obj.x)}, ${fmt(obj.z)})`, 'disturbance');

    const t = this._task;
    if (t && !t.observed && t.objectId === obj.id && t.at && PRE_GRASP.has(t.stage)) {
      t.at = { x: obj.x, z: obj.z };
      t.stage = 'approach';
      t.dwell = 0;
      this._event(`Pick target stale: ${obj.name} moved; re-approaching`, 'warn');
    }
    return true;
  }

  // ---- task execution -----------------------------------------------------

  _start(task, label) {
    const replaced = this._task ? ` (replaces: ${this._task.label})` : '';
    task.label = label;
    task.dwell = 0;
    this._task = task;
    this._speed = 0;
    this._wpKey = '';
    const paused = this.stopped ? ' (waiting for resume)' : '';
    this._event(`${label}${replaced}${paused}`, 'command');
  }

  _advance(h) {
    const t = this._task;
    if (DWELL_STAGES.has(t.stage)) {
      t.dwell += h;
      if (t.dwell >= DWELL) this._finishStage();
      return;
    }
    const wp = this._waypoint();
    const key = `${wp.x.toFixed(4)},${wp.y.toFixed(4)},${wp.z.toFixed(4)}`;
    if (key !== this._wpKey) {
      this._wpKey = key;
      this._speed = 0;
    }
    const dx = wp.x - this.tool.x;
    const dy = wp.y - this.tool.y;
    const dz = wp.z - this.tool.z;
    const dist = Math.hypot(dx, dy, dz);
    // Trapezoid-like profile: ramp up, cruise, brake into the waypoint.
    this._speed = Math.max(0.05, Math.min(VMAX, this._speed + ACCEL * h, Math.sqrt(2 * ACCEL * dist)));
    const travel = this._speed * h;
    if (dist <= Math.max(travel, EPS)) {
      this.tool.x = wp.x;
      this.tool.y = wp.y;
      this.tool.z = wp.z;
      this._speed = 0;
      this._carry();
      if (wp.final) this._finishStage();
      return;
    }
    const k = travel / dist;
    this.tool.x += dx * k;
    this.tool.y += dy * k;
    this.tool.z += dz * k;
    this._carry();
  }

  // Current waypoint for the active stage. `final` marks the stage goal; a
  // non-final waypoint is the vertical rise that precedes horizontal travel.
  _waypoint() {
    const t = this._task;
    const tool = this.tool;
    const travel = (x, z) => {
      const far = Math.hypot(x - tool.x, z - tool.z) > EPS;
      if (far && tool.y < HOVER_Y - EPS) return { x: tool.x, y: HOVER_Y, z: tool.z, final: false };
      return { x, y: HOVER_Y, z, final: true };
    };
    const bin = t.binId ? this._bin(t.binId) : null;
    switch (t.stage) {
      case 'approach':
        return travel(t.at.x, t.at.z);
      case 'descend':
        return { x: t.at.x, y: GRASP_Y, z: t.at.z, final: true };
      case 'carry':
        return travel(bin.x, bin.z);
      case 'lower':
        return { x: bin.x, y: GRASP_Y, z: bin.z, final: true };
      case 'hover':
        return travel(t.x, t.z);
      case 'lift':
      case 'retreat':
        return { x: tool.x, y: HOVER_Y, z: tool.z, final: true };
      default:
        return { x: tool.x, y: tool.y, z: tool.z, final: true }; // dwell
    }
  }

  _finishStage() {
    const t = this._task;
    const obj = t.objectId ? this._object(t.objectId) : null;
    t.dwell = 0;
    switch (t.stage) {
      case 'approach':
        t.stage = 'descend';
        break;
      case 'descend':
        t.stage = 'grasp';
        break;
      case 'grasp':
        if (Math.hypot(obj.x - this.tool.x, obj.z - this.tool.z) > 0.03) {
          if (t.observed) {
            this._task = null;
            this._event('Grasp missed. Reacquire target.', 'error');
            break;
          }
          t.at = { x: obj.x, z: obj.z };
          t.stage = 'approach';
          this._event(`Grasp verification failed: ${obj.name} not at target; re-approaching`, 'warn');
        } else {
          this.held = obj.id;
          t.stage = 'lift';
          this._event(`Verified grasp: holding ${obj.name}`, 'verify');
        }
        break;
      case 'lift':
        if (t.binId) t.stage = 'carry';
        else this._done(`Pick complete: holding ${obj.name}`);
        break;
      case 'carry': {
        const bin = this._bin(t.binId);
        const blocker = this._occupant(bin, obj.id);
        if (blocker) {
          this._task = null;
          this._event(
            `Place aborted: ${bin.name} is occupied by ${blocker.name}; still holding ${obj.name}`,
            'error',
          );
        } else {
          t.stage = 'lower';
        }
        break;
      }
      case 'lower':
        t.stage = 'release';
        break;
      case 'release': {
        const bin = this._bin(t.binId);
        this.held = null;
        obj.x = round(this.tool.x);
        obj.z = round(this.tool.z);
        t.stage = 'retreat';
        if (this._binOf(obj) === bin) this._event(`Verified: ${obj.name} is in ${bin.name}`, 'verify');
        else this._event(`Verification failed: ${obj.name} is not in ${bin.name}`, 'error');
        break;
      }
      case 'retreat':
        this._done(
          `${t.kind === 'transfer' ? 'Transfer' : 'Place'} complete: ${obj.name} in ${this._bin(t.binId).name}`,
        );
        break;
      case 'hover':
        this._done(`Reached hover point (${fmt(t.x)}, ${fmt(t.z)})`);
        break;
    }
  }

  _done(message) {
    this._task = null;
    this._speed = 0;
    this._event(message, 'done');
  }

  // ---- helpers ------------------------------------------------------------

  _carry() {
    if (!this.held) return;
    const obj = this._object(this.held);
    obj.x = this.tool.x;
    obj.z = this.tool.z;
  }

  _sync() {
    this._carry();
    if (!this._task) {
      this.phase = 'Idle';
      this.target = null;
      return;
    }
    this.phase = this._phaseText();
    const wp = this._waypoint();
    this.target = { x: wp.x, y: wp.y, z: wp.z };
  }

  _phaseText() {
    const t = this._task;
    if (!t) return 'Idle';
    const obj = t.objectId ? this._object(t.objectId).name : null;
    const bin = t.binId ? this._bin(t.binId).name : null;
    switch (t.stage) {
      case 'approach':
        return `Approaching ${obj}`;
      case 'descend':
        return `Descending to ${obj}`;
      case 'grasp':
        return `Grasping ${obj}`;
      case 'lift':
        return `Lifting ${obj}`;
      case 'carry':
        return `Carrying ${obj} to ${bin}`;
      case 'lower':
        return `Lowering ${obj} into ${bin}`;
      case 'release':
        return `Releasing ${obj} into ${bin}`;
      case 'retreat':
        return `Retreating from ${bin}`;
      default:
        return obj ? `Moving ${obj} to hover point` : 'Moving to hover point';
    }
  }

  _busyActuating() {
    return !!this._task && DWELL_STAGES.has(this._task.stage);
  }

  _object(id) {
    return this.objects.find((o) => o.id === id) ?? null;
  }

  _bin(id) {
    return this.bins.find((b) => b.id === id) ?? null;
  }

  _inBin(p, bin) {
    const half = BIN_SIZE / 2;
    return Math.abs(p.x - bin.x) <= half && Math.abs(p.z - bin.z) <= half;
  }

  _binOf(obj) {
    if (this.held === obj.id) return null;
    return this.bins.find((b) => this._inBin(obj, b)) ?? null;
  }

  // Each bin holds one cube. Returns the object resting in `bin`, if any.
  _occupant(bin, exceptId) {
    return this.objects.find((o) => o.id !== exceptId && this._binOf(o) === bin) ?? null;
  }

  _freeSpot(p, selfId) {
    if (p.x < TABLE.minX + 0.2 || p.x > 0.7 || p.z < TABLE.minZ + 0.2 || p.z > TABLE.maxZ - 0.2)
      return false;
    if (Math.hypot(p.x - ROBOT_BASE.x, p.z - ROBOT_BASE.z) < 0.3) return false;
    return this.objects.every(
      (o) => o.id === selfId || Math.hypot(o.x - p.x, o.z - p.z) >= CUBE_SIDE + 0.07,
    );
  }

  _reject(message) {
    this._event(message, 'reject');
    return false;
  }

  _event(message, kind) {
    this.events.push({ time: round(this.time), message, kind });
    if (this.events.length > MAX_EVENTS) this.events.shift();
  }
}

function round(v) {
  return Math.round(v * 1000) / 1000;
}

function fmt(v) {
  return (Math.round(v * 100) / 100).toString();
}
