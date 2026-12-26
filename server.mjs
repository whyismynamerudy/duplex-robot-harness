import http from 'node:http';
import { readFile } from 'node:fs/promises';
const assets = new Set([
  'index.html',
  'oracle.html',
  'sensor.mjs',
  'perception.mjs',
  'sensor.css',
  'bench.mjs',
  'style.css',
  'app.mjs',
  'scene.mjs',
  'simulation.mjs',
  'node_modules/three/build/three.module.js',
  'node_modules/three/examples/jsm/controls/OrbitControls.js',
  'node_modules/three/examples/jsm/geometries/RoundedBoxGeometry.js',
]);
const mime = { html: 'text/html', css: 'text/css', js: 'text/javascript', mjs: 'text/javascript' };
const server = http.createServer(async (req, res) => {
  const file = req.url === '/' ? 'index.html' : req.url.slice(1);
  if (!assets.has(file)) return res.writeHead(404).end();
  try {
    const data = await readFile(new URL(file, import.meta.url));
    res.writeHead(200, { 'Content-Type': mime[file.split('.').pop()], 'Cache-Control': 'no-store' });
    res.end(data);
  } catch {
    res.writeHead(500).end();
  }
});
server.listen(Number(process.env.PORT || 4173), '127.0.0.1', () =>
  console.log('Duplex on http://127.0.0.1:' + server.address().port),
);
