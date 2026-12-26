// A small, closed vocabulary for the simulated workcell. One cube per colour.
function classify(r, g, b) {
  if (r > 95 && r > g * 1.75 && r > b * 1.8) return 'red';
  if (r > 110 && g > r * 0.56 && g < r * 0.92 && b < g * 0.5) return 'amber';
  if (b > 110 && b > g * 1.55 && r < g * 0.65) return 'blue';
}

// Segment connected regions in the RGB frame. Exclude edge fragments and
// slivers so an object exiting the image does not drag its remembered pose.
export function detect({ data, width: w, height: h }, project) {
  const mask = new Uint8Array(w * h),
    queue = new Int32Array(w * h);
  const ids = [null, 'red', 'amber', 'blue'];
  for (let i = 0; i < mask.length; i++) {
    const j = 4 * i,
      c = classify(data[j], data[j + 1], data[j + 2]);
    if (c) mask[i] = ids.indexOf(c);
  }
  const best = new Map();
  for (let i = 0; i < mask.length; i++) {
    const c = mask[i];
    if (!c) continue;
    let n = 1,
      l = w,
      r = 0,
      t = h,
      b = 0;
    queue[0] = i;
    mask[i] = 0;
    for (let k = 0; k < n; k++) {
      const p = queue[k],
        x = p % w,
        y = Math.floor(p / w);
      l = Math.min(l, x);
      r = Math.max(r, x);
      t = Math.min(t, y);
      b = Math.max(b, y);
      for (const j of [p - w, p + w, x ? p - 1 : -1, x < w - 1 ? p + 1 : -1]) {
        if (mask[j] === c) {
          mask[j] = 0;
          queue[n++] = j;
        }
      }
    }
    const bw = r - l + 1,
      bh = b - t + 1;
    if (
      n < 270 ||
      l < 2 ||
      t < 2 ||
      r >= w - 2 ||
      b >= h - 2 ||
      bw / bh < 0.48 ||
      bw / bh > 1.55 ||
      n / (bw * bh) < 0.49
    )
      continue;
    const u = l + bw / 2,
      v = t + bh / 2,
      p = project(u, v);
    if (!p || Math.abs(p.x) > 1.65 || Math.abs(p.z) > 1) continue;
    const id = ids[c];
    if (n > (best.get(id)?.pixels || 0)) best.set(id, { id, ...p, u, v, pixels: n });
  }
  return [...best.values()];
}
export const title = (id) => id[0].toUpperCase() + id.slice(1) + ' cube';
export class Memory {
  tracks = new Map();
  revision = 0;
  time = -1;
  update(detections, time, pan, held) {
    if (time <= this.time) return [];
    this.time = time;
    this.revision++;
    const changes = [],
      seen = new Set();
    for (const d of detections) {
      if (d.id === held) continue; // table-plane assumption fails during transport
      const prev = this.tracks.get(d.id);
      seen.add(d.id);
      const distance = prev ? Math.hypot(prev.x - d.x, prev.z - d.z) : 0;
      const jump = distance > 0.055;
      const msg = !prev
        ? 'first seen'
        : jump
          ? 'moved ' + Math.round(distance * 100) + ' cm'
          : !prev.visible
            ? 'reacquired'
            : null;
      if (msg) changes.push(title(d.id) + ' · ' + msg);
      this.tracks.set(d.id, {
        ...d,
        time,
        pan,
        frame: 'table',
        revision: this.revision,
        visible: true,
        stable: !prev || !prev.visible || jump ? 1 : prev.stable + 1,
      });
    }
    for (const track of this.tracks.values()) {
      if (track.visible && !seen.has(track.id)) {
        track.visible = false;
        changes.push(title(track.id) + (held === track.id ? ' · lifted' : ' · lost sight'));
      }
    }
    return changes;
  }
  target(id, now) {
    const t = this.tracks.get(id);
    return t?.visible && t.stable >= 2 && now >= t.time && now - t.time <= 0.45 ? { ...t } : null;
  }
}
