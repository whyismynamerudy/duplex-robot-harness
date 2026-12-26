import * as T from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

export const colors = { red: '#f34b3d', blue: '#1970ef', amber: '#ffad11', A: '#386be3', B: '#119b82' };
const v = (...args) => new T.Vector3(...args);
export function workspace(host, sim, select, sensor = false) {
  const scene = new T.Scene(),
    renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
  const canvas = renderer.domElement;
  host.prepend(canvas);
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.65));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const cam = new T.OrthographicCamera(-2, 2, 2, -2, 0.01, 30);
  const controls = new OrbitControls(cam, canvas);
  controls.enablePan = false;
  controls.minZoom = 0.72;
  controls.maxZoom = 2.4;
  controls.maxPolarAngle = 1.43;
  const light = new T.DirectionalLight(0xfff8eb, 2.15);
  light.position.set(-3, 6, 3);
  light.castShadow = true;
  Object.assign(light.shadow.camera, { left: -3, right: 3, top: 3, bottom: -3, near: 0.1, far: 14 });
  light.shadow.mapSize.set(2048, 2048);
  light.shadow.normalBias = 0.004;
  light.shadow.bias = -0.0002;
  scene.add(light, new T.HemisphereLight(0xf6faff, 0xbac6df, 1.85));
  const rim = new T.DirectionalLight(0xc8e4ff, 1.1);
  rim.position.set(2, 2, -4);
  scene.add(rim);
  const ink = 0x222c3c,
    white = 0xe7ebf1,
    gray = 0x818e9e,
    cobalt = sensor ? 0x374557 : 0x245df5;
  function group(x = 0, y = 0, z = 0, parent = scene) {
    const g = new T.Group();
    parent.add(g);
    g.position.set(x, y, z);
    return g;
  }
  function mesh(parent, geo, color, x, y, z) {
    const mat = color.isMaterial
      ? color
      : new T.MeshStandardMaterial({ color, roughness: 0.52, metalness: 0.16 });
    const m = new T.Mesh(geo, mat);
    m.position.set(x, y, z);
    parent.add(m);
    m.castShadow = m.receiveShadow = true;
    return m;
  }
  function box(p, c, x, y, z, w, h, d, r = 0.01) {
    return mesh(p, r ? new RoundedBoxGeometry(w, h, d, 2, r) : new T.BoxGeometry(w, h, d), c, x, y, z);
  }
  function cyl(p, c, x, y, z, r, h) {
    return mesh(p, new T.CylinderGeometry(r, r, h, 48), c, x, y, z);
  }
  const shadow = new T.Mesh(new T.PlaneGeometry(30, 30), new T.ShadowMaterial({ opacity: 0.13 }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = -0.29;
  shadow.receiveShadow = true;
  scene.add(shadow);
  box(scene, ink, 0, -0.095, 0, 3.29, 0.1, 1.99, 0.035);
  box(scene, 0xd8e0e9, 0, -0.04, 0, 3.3, 0.08, 2, 0.025);
  for (const x of [-1.55, 1.55])
    for (const z of [-0.91, 0.91]) {
      cyl(scene, ink, x, -0.19, z, 0.066, 0.16);
      cyl(scene, gray, x, 0.001, z, 0.018, 0.004);
      cyl(scene, ink, x, 0.004, z, 0.008, 0.003);
    }
  const grid = new T.GridHelper(3, 24, 0x9faec1, 0xa8b6c4);
  grid.scale.z = 0.625;
  grid.position.y = 0.002;
  grid.material.transparent = true;
  grid.material.opacity = 0.48;
  scene.add(grid);
  const items = {},
    labels = {},
    picks = [];
  function label(o, parent) {
    items[o.id] = parent;
    if (sensor) return;
    const el = document.createElement('button');
    el.className = 'tag';
    el.style.setProperty('--color', colors[o.id]);
    el.textContent = o.name;
    el.onclick = () => select(o.id);
    host.append(el);
    labels[o.id] = el;
    parent.traverse((m) => {
      if (m.isMesh) {
        m.userData.id = o.id;
        picks.push(m);
      }
    });
  }
  for (const b of sim.bins) {
    const g = group(b.x, 0, b.z),
      c = sensor && b.id === 'A' ? 0x6a7389 : colors[b.id];
    box(g, b.id === 'A' ? 0xb5ccff : 0xa6e0d5, 0, 0.008, 0, 0.58, 0.016, 0.58);
    for (const s of [-1, 1]) {
      box(g, c, 0.28 * s, 0.055, 0, 0.026, 0.11, 0.58);
      box(g, c, 0, 0.055, 0.28 * s, 0.56, 0.11, 0.026);
    }
    label(b, g);
  }
  for (const o of sim.objects) {
    const g = group();
    box(g, colors[o.id], 0, 0, 0, 0.13, 0.13, 0.13, 0.009);
    label(o, g);
  }
  // Two-link inverse kinematics in a rotating vertical plane.
  const base = group(-0.55, 0, -0.48);
  for (const [y, r, h, c] of [
    [0.03, 0.223, 0.06, ink],
    [0.088, 0.19, 0.06, gray],
    [0.16, 0.174, 0.095, white],
    [0.223, 0.17, 0.03, cobalt],
    [0.268, 0.151, 0.055, ink],
  ])
    cyl(base, c, 0, y, 0, r, h);
  for (let i = 0; i < 8; i++)
    cyl(
      base,
      gray,
      0.205 * Math.cos((i * Math.PI) / 4),
      0.063,
      0.205 * Math.sin((i * Math.PI) / 4),
      0.009,
      0.01,
    );
  const turret = group(0, 0.38, 0, base);
  const links = [group(0, 0, 0, turret), group(0, 0, 0, turret)];
  const lengths = [1.13, 1.09];
  function joint(p, x, r) {
    for (const [d, h, f, c] of [
      [0, 2, 1, white],
      [0, 2.08, 0.82, ink],
      [0, 2.14, 0.65, cobalt],
      [0, 2.18, 0.43, ink],
      [0, 2.21, 0.29, gray],
    ]) {
      const m = cyl(p, c, x, 0, d, r * f, r * h);
      m.rotation.x = Math.PI / 2;
    }
    for (let i = 0; i < 6; i++)
      cyl(
        p,
        white,
        x + r * 0.55 * Math.cos((i * Math.PI) / 3),
        r * 0.55 * Math.sin((i * Math.PI) / 3),
        r * 1.08,
        0.006,
        0.01,
      ).rotation.x = Math.PI / 2;
  }
  links.forEach((g, i) => {
    const len = lengths[i],
      w = i ? 0.18 : 0.235;
    box(g, white, len / 2, 0, 0, len, w, w, 0.055);
    for (const s of [-1, 1]) {
      box(g, ink, len * 0.52, 0, s * w * 0.49, len * 0.54, 0.067, 0.018, 0.009);
      box(g, cobalt, len * 0.36, 0, s * w * 0.51, len * 0.17, 0.024, 0.02);
      for (let j = 0; j < 4; j++)
        box(g, gray, len * 0.63 + 0.028 * j, 0, s * w * 0.52, 0.009, 0.04, 0.011);
    }
    joint(g, 0, i ? 0.142 : 0.164);
  });
  joint(links[1], lengths[1], 0.105);
  const grip = group();
  cyl(grip, ink, 0, 0.226, 0, 0.076, 0.097);
  cyl(grip, cobalt, 0, 0.185, 0, 0.078, 0.026);
  box(grip, gray, 0, 0.142, 0, 0.253, 0.064, 0.105);
  const fingers = [-1, 1].map((s) => {
    const g = group(0, 0, 0, grip);
    box(g, ink, 0, 0.064, 0, 0.028, 0.15, 0.066);
    box(g, gray, -s * 0.012, 0.012, 0, 0.024, 0.063, 0.061, 0.004);
    return g;
  });
  const marker = new T.Mesh(
    new T.RingGeometry(0.125, 0.137, 52),
    new T.MeshBasicMaterial({ color: cobalt, side: T.DoubleSide }),
  );
  marker.rotation.x = -Math.PI / 2;
  scene.add(marker);
  const route = new T.Line(
    new T.BufferGeometry().setFromPoints([v(), v()]),
    new T.LineDashedMaterial({ color: cobalt, dashSize: 0.045, gapSize: 0.025 }),
  );
  route.frustumCulled = false;
  scene.add(route);
  let mode = 'Orbit',
    width,
    height,
    down;
  function resize() {
    width = host.clientWidth;
    height = host.clientHeight;
    renderer.setSize(width, height);
    const w = Math.max(4.18, ((mode === 'Top' ? 2.65 : 3.16) * width) / height);
    Object.assign(cam, {
      left: -w / 2,
      right: w / 2,
      top: (w * height) / width / 2,
      bottom: (-w * height) / width / 2,
    });
    cam.updateProjectionMatrix();
  }
  if (!sensor) new ResizeObserver(resize).observe(host);
  function view(name) {
    mode = name;
    cam.zoom = 1;
    cam.position.set(
      ...(name === 'Top' ? [0, 7, 0.001] : name === 'Front' ? [0, 2, 6] : [-1.55, 4.55, 6]),
    );
    controls.target.set(0, name === 'Top' ? 0 : 0.46, 0);
    controls.enableRotate = name === 'Orbit';
    controls.update();
    resize();
  }
  if (!sensor) view(mode);
  canvas.onpointerdown = (e) => (down = [e.clientX, e.clientY]);
  canvas.onpointerup = (e) => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const rect = canvas.getBoundingClientRect(),
      ray = new T.Raycaster();
    ray.setFromCamera(
      { x: ((e.clientX - rect.left) / width) * 2 - 1, y: 1 - ((e.clientY - rect.top) / height) * 2 },
      cam,
    );
    const hit = ray.intersectObjects(picks, false)[0];
    if (hit) select(hit.object.userData.id);
    else {
      const p = ray.ray.intersectPlane(new T.Plane(v(0, 1, 0), 0), v());
      if (p && Math.abs(p.x) < 1.65 && Math.abs(p.z) < 1) select({ x: p.x, z: p.z });
    }
  };
  function pose(state) {
    const t = state.tool,
      dx = t.x + 0.55,
      dz = t.z + 0.48,
      dy = t.y + 0.275 - 0.38;
    const r = Math.hypot(dx, dz),
      [a, b] = lengths;
    const bend = Math.acos(T.MathUtils.clamp((r * r + dy * dy - a * a - b * b) / (2 * a * b), -1, 1));
    const theta = Math.atan2(dy, r) + Math.atan2(b * Math.sin(bend), a + b * Math.cos(bend));
    turret.rotation.y = -Math.atan2(dz, dx);
    links[0].rotation.z = theta;
    links[1].rotation.z = theta - bend;
    links[1].position.set(a * Math.cos(theta), a * Math.sin(theta), 0);
    grip.position.set(t.x, t.y, t.z);
    fingers.forEach((g, i) => (g.position.x = (i ? 1 : -1) * (state.held ? 0.089 : 0.114)));
    for (const o of state.objects) items[o.id].position.set(o.x, state.held === o.id ? t.y : 0.065, o.z);
  }
  // Only the RGB image and calibrated rays cross the simulated camera boundary.
  if (sensor) {
    controls.dispose();
    canvas.onpointerdown = canvas.onpointerup = null;
    const w = 800,
      h = 450,
      lens = new T.PerspectiveCamera(32, w / h, 0.05, 15);
    lens.position.set(0, 2.4, 2.35);
    marker.visible = route.visible = false;
    renderer.setPixelRatio(1);
    renderer.setSize(w, h, false);
    renderer.setClearColor(0xdbe4ee);
    const buffer = document.createElement('canvas');
    buffer.width = w;
    buffer.height = h;
    const ctx = buffer.getContext('2d', { willReadFrequently: true });
    return {
      capture(state, pan) {
        pose(state);
        lens.lookAt(pan, 0.12, 0);
        renderer.render(scene, lens);
        ctx.drawImage(canvas, 0, 0);
        return ctx.getImageData(0, 0, w, h);
      },
      project(u, vv, y = 0.065) {
        const ray = new T.Raycaster();
        ray.setFromCamera({ x: (2 * u) / w - 1, y: 1 - (2 * vv) / h }, lens);
        const p = ray.ray.intersectPlane(new T.Plane(v(0, 1, 0), -y), v());
        return p && { x: p.x, z: p.z };
      },
    };
  }
  function draw(state, selected, show) {
    pose(state);
    const t = state.tool;
    const point = items[selected]?.position || selected;
    marker.position.set(point.x, point.y ? point.y - 0.06 : 0.024, point.z);
    marker.visible = !state.bins.some((b) => b.id === selected);
    route.visible = !!state.target;
    if (state.target) {
      const p = state.target,
        attr = route.geometry.attributes.position;
      attr.setXYZ(0, t.x, t.y, t.z);
      attr.setXYZ(1, p.x, p.y, p.z);
      attr.needsUpdate = true;
      route.computeLineDistances();
    }
    renderer.render(scene, cam);
    for (const [id, el] of Object.entries(labels)) {
      const p = items[id].position.clone();
      if (!p.y) p.z -= 0.24;
      p.project(cam);
      el.hidden = !show;
      el.classList.toggle('chosen', id === selected);
      el.style.left = ((p.x + 1) * width) / 2 + 'px';
      el.style.top = ((1 - p.y) * height) / 2 + 'px';
    }
  }
  return { draw, view, controls };
}
