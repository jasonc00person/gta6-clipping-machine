// The 3D kit: materials, props, sets (rooms and places), the little people and their poses.
// Units are metres. Sets are built around the origin and seen from +z looking toward -z.
import * as THREE from './vendor/three.module.min.js';
export { THREE };

const TAU = Math.PI * 2;
export const clamp01 = (x) => Math.max(0, Math.min(1, x));
export const lerp = (a, b, k) => a + (b - a) * k;
export const ease = (k) => k * k * (3 - 2 * k);

// ---------- building blocks ----------

const mat = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.86, metalness: 0, ...o });
const lit = (color, k = 1.4) => new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: k, roughness: 1 });
const asMat = (c, o) => (c && c.isMaterial ? c : mat(c, o));

function put(geo, m, x = 0, y = 0, z = 0) {
  const o = new THREE.Mesh(geo, m);
  o.position.set(x, y, z);
  o.castShadow = o.receiveShadow = true;
  return o;
}
const box = (w, h, d, c, x, y, z, o) => put(new THREE.BoxGeometry(w, h, d), asMat(c, o), x, y, z);
const cyl = (r, h, c, x, y, z, seg = 20, r2 = r) => put(new THREE.CylinderGeometry(r2, r, h, seg), asMat(c), x, y, z);
const ball = (r, c, x, y, z, o) => put(new THREE.SphereGeometry(r, 28, 20), asMat(c, o), x, y, z);
const cap = (r, len, c, x, y, z) => put(new THREE.CapsuleGeometry(r, len, 6, 18), asMat(c), x, y, z);
const rock = (r, c, x, y, z, detail = 1) =>
  put(new THREE.IcosahedronGeometry(r, detail), asMat(c, { flatShading: true }), x, y, z);

// a box with soft edges: sofas, beds, cushions
function soft(w, h, d, c, x, y, z, r = 0.06) {
  const s = new THREE.Shape();
  const a = w / 2 - r, b = h / 2 - r;
  s.absarc(a, b, r, 0, Math.PI / 2).absarc(-a, b, r, Math.PI / 2, Math.PI)
    .absarc(-a, -b, r, Math.PI, 1.5 * Math.PI).absarc(a, -b, r, 1.5 * Math.PI, TAU);
  const g = new THREE.ExtrudeGeometry(s, { depth: d - 2 * r, bevelEnabled: true, bevelSize: r, bevelThickness: r, bevelSegments: 3, curveSegments: 6 });
  g.translate(0, 0, -(d - 2 * r) / 2);
  return put(g, asMat(c), x, y, z);
}

let glowTex;
function glow(color, size, x, y, z, opacity = 0.55) {
  if (!glowTex) {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d'), gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(255,255,255,1)');
    gr.addColorStop(0.25, 'rgba(255,255,255,.4)');
    gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr;
    g.fillRect(0, 0, 128, 128);
    glowTex = new THREE.CanvasTexture(c);
  }
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false }));
  s.scale.set(size, size, 1);
  s.position.set(x, y, z);
  return s;
}

// a flat panel drawn with the 2D canvas: signs, posters, screens, floor patterns
function panel(w, h, draw, { px = 256, glowing = 0, repeat = null } = {}) {
  const c = document.createElement('canvas');
  c.width = Math.round(w * px);
  c.height = Math.round(h * px);
  draw(c.getContext('2d'), c.width, c.height);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  if (repeat) { tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.repeat.set(...repeat); }
  const m = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.9, transparent: true });
  if (glowing) { m.emissive = new THREE.Color('#fff'); m.emissiveMap = tex; m.emissiveIntensity = glowing; }
  const o = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m);
  o.receiveShadow = true;
  return o;
}
function sign(text, w, h, { bg = '#1d3557', fg = '#fff', font = 'Anton', glowing = 0 } = {}) {
  return panel(w, h, (g, W, H) => {
    g.fillStyle = bg;
    g.fillRect(0, 0, W, H);
    g.fillStyle = fg;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    let size = H * 0.66;
    g.font = `${size}px ${font}`;
    const tw = g.measureText(text).width;
    if (tw > W * 0.88) g.font = `${(size *= (W * 0.88) / tw)}px ${font}`;
    g.fillText(text, W / 2, H * 0.54);
  }, { glowing });
}
function checker(w, d, a, b, tile = 0.6) {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = a; g.fillRect(0, 0, 64, 64);
  g.fillStyle = b; g.fillRect(0, 0, 32, 32); g.fillRect(32, 32, 32, 32);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(w / tile / 2, d / tile / 2);
  tex.magFilter = THREE.NearestFilter;
  const p = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.9 }));
  p.receiveShadow = true;
  p.rotation.x = -Math.PI / 2;
  p.position.z = 1.5;
  return p;
}
function tooth(g, cx, cy, s, color = '#fff') {
  g.fillStyle = color;
  g.beginPath();
  g.moveTo(cx - s * 0.5, cy - s * 0.25);
  g.bezierCurveTo(cx - s * 0.55, cy - s * 0.75, cx - s * 0.1, cy - s * 0.6, cx, cy - s * 0.48);
  g.bezierCurveTo(cx + s * 0.1, cy - s * 0.6, cx + s * 0.55, cy - s * 0.75, cx + s * 0.5, cy - s * 0.25);
  g.bezierCurveTo(cx + s * 0.48, cy + s * 0.2, cx + s * 0.34, cy + s * 0.62, cx + s * 0.24, cy + s * 0.62);
  g.bezierCurveTo(cx + s * 0.12, cy + s * 0.62, cx + s * 0.14, cy + s * 0.12, cx, cy + s * 0.12);
  g.bezierCurveTo(cx - s * 0.14, cy + s * 0.12, cx - s * 0.12, cy + s * 0.62, cx - s * 0.24, cy + s * 0.62);
  g.bezierCurveTo(cx - s * 0.34, cy + s * 0.62, cx - s * 0.48, cy + s * 0.2, cx - s * 0.5, cy - s * 0.25);
  g.fill();
}
function tree(x, z, s = 1, c = '#4f9d4b') {
  const t = new THREE.Group();
  t.add(cyl(0.09 * s, 1.1 * s, '#7a5236', 0, 0.55 * s, 0, 8));
  t.add(rock(0.75 * s, c, 0, 1.75 * s, 0), rock(0.5 * s, c, 0.35 * s, 2.3 * s, 0.1 * s), rock(0.45 * s, c, -0.4 * s, 2.15 * s, -0.1 * s));
  t.position.set(x, 0, z);
  return t;
}
function lamp(x, z, color = '#ffd9a0', power = 14) {
  const l = new THREE.Group();
  l.add(cyl(0.16, 0.04, '#33353d', 0, 0.02, 0), cyl(0.02, 1.45, '#33353d', 0, 0.74, 0, 8));
  const shade = put(new THREE.CylinderGeometry(0.16, 0.26, 0.34, 24, 1, true), lit(color, 1.1), 0, 1.6, 0);
  shade.material.side = THREE.DoubleSide;
  shade.castShadow = false;
  l.add(shade, glow(color, 2.4, 0, 1.6, 0.05, 0.5));
  const p = new THREE.PointLight(color, power, 9, 1.6);
  p.position.set(0, 1.55, 0.1);
  l.add(p);
  l.position.set(x, 0, z);
  return l;
}
function windowPane(w, h, sky, x, y, z, stars = false) {
  const g = new THREE.Group();
  const pane = panel(w, h, (c, W, H) => {
    const gr = c.createLinearGradient(0, 0, 0, H);
    gr.addColorStop(0, sky[0]); gr.addColorStop(1, sky[1]);
    c.fillStyle = gr; c.fillRect(0, 0, W, H);
    if (stars) {
      c.fillStyle = '#fff';
      for (let i = 0; i < 40; i++) c.fillRect((i * 97) % W, (i * 53) % (H * 0.7), 3, 3);
    }
  }, { glowing: stars ? 0.5 : 0.9 });
  g.add(pane);
  const f = '#f4f1ea', t = 0.07;
  g.add(box(w + 2 * t, t, 0.08, f, 0, h / 2, 0), box(w + 2 * t, t, 0.08, f, 0, -h / 2, 0), box(t, h, 0.08, f, -w / 2, 0, 0),
    box(t, h, 0.08, f, w / 2, 0, 0), box(t * 0.6, h, 0.06, f, 0, 0, 0), box(w, t * 0.6, 0.06, f, 0, 0, 0));
  g.position.set(x, y, z + 0.02);
  return g;
}

// ---------- the light and the sky for each time of day ----------

const MOODS = {
  day: { sky: ['#bfe0ff', '#eef6ff'], hemi: ['#ffffff', '#c9c2b8', 1.5], key: ['#fff1dc', 2.6, [3.5, 7, 5]], fog: ['#e4f0fb', 14, 60] },
  clinic: { sky: ['#d9f1ea', '#f1fbf8'], hemi: ['#ffffff', '#9cc4b8', 0.85], key: ['#fff6e6', 1.7, [2.5, 6, 5]], fog: ['#e3f5ef', 14, 60] },
  warm: { sky: ['#2b1a14', '#5b3421'], hemi: ['#ffcfa0', '#4b2f22', 0.7], key: ['#ffb27a', 1.1, [-3, 5, 4]], fog: ['#3a2218', 10, 40] },
  night: { sky: ['#0a0f2c', '#1a2250'], hemi: ['#6f80ff', '#12162e', 0.5], key: ['#8ea0ff', 0.8, [3, 6, 2.5]], fog: ['#0f1535', 9, 38], fill: 1.1 },
  sunset: { sky: ['#ff9d6a', '#ffd9a8'], hemi: ['#ffd9b5', '#8a6a52', 1.05], key: ['#ffad62', 3.0, [-6, 3.2, -1.5]], fog: ['#ffc898', 16, 70], fill: 1.0 },
};

// ---------- sets ----------

function roomShell(g, { floor, wall, w = 9, d = 7, back = -2.4, h = 5 }) {
  g.add(floor);
  g.add(box(w, h, 0.2, wall, 0, h / 2, back - 0.1), box(0.2, h, d, wall, -w / 2, h / 2, back + d / 2));
  g.add(box(w, 0.14, 0.06, '#f4f1ea', 0, 0.07, back + 0.03));
}

export const SETS = {
  // a dentist's room: the chair, the big lamp, a tooth on the wall
  clinic(g) {
    roomShell(g, { floor: checker(9, 8, '#e8eef0', '#d6e0e4'), wall: '#6fb3a2' });
    g.add(box(9, 0.9, 0.04, '#9fd1c3', 0, 0.45, -2.38));
    const poster = panel(1.1, 1.4, (c, W, H) => {
      c.fillStyle = '#fff'; c.fillRect(0, 0, W, H);
      c.fillStyle = '#2f7f6f'; c.fillRect(0, 0, W, H * 0.16);
      tooth(c, W / 2, H * 0.55, W * 0.5, '#8fd3c2');
    });
    poster.position.set(-1.9, 1.95, -2.36);
    g.add(poster, box(1.2, 1.5, 0.04, '#e9e4da', -1.9, 1.95, -2.39));
    // chair: reclined, facing the camera a little to the right
    const ch = new THREE.Group(), teal = '#59b7a2';
    ch.add(cyl(0.42, 0.1, '#c9d2d6', 0, 0.05, 0), cyl(0.12, 0.42, '#aeb8bd', 0, 0.3, 0));
    ch.add(soft(0.72, 0.16, 0.7, teal, 0, 0.58, 0.05));
    const backr = soft(0.72, 0.16, 1.05, teal, 0, 1.09, -0.6);
    backr.rotation.x = 1.1;
    const headr = soft(0.42, 0.14, 0.3, '#3f9e89', 0, 1.7, -0.88);
    headr.rotation.x = 1.1;
    const legr = soft(0.66, 0.14, 0.75, teal, 0, 0.42, 0.72);
    legr.rotation.x = 0.32;
    ch.add(backr, headr, legr);
    ch.rotation.y = 0.25;
    g.add(ch);
    // the lamp on its arm
    const arm = new THREE.Group();
    arm.add(cyl(0.035, 2.2, '#dfe5e8', 0.9, 2.3, -1.2, 8));
    const a2 = cyl(0.03, 1.3, '#dfe5e8', 0.45, 2.55, -0.75, 8);
    a2.rotation.set(0.9, 0, 0.75);
    arm.add(a2);
    const head = new THREE.Group();
    head.add(cyl(0.3, 0.1, '#eef2f4', 0, 0, 0, 28), cyl(0.24, 0.02, lit('#fff6d8', 2.2), 0, -0.06, 0, 28));
    head.position.set(0.05, 2.3, -0.2);
    head.rotation.set(0.5, 0, -0.2);
    arm.add(head, glow('#fff3c4', 1.3, 0.05, 2.22, -0.1, 0.4));
    const sp = new THREE.PointLight('#fff4d6', 3, 6, 1.5);
    sp.position.set(0.05, 2.1, 0.0);
    arm.add(sp);
    g.add(arm);
    // tray and cabinet
    g.add(cyl(0.03, 0.9, '#c9d2d6', -0.95, 0.45, 0.35, 8), cyl(0.3, 0.04, '#eef2f4', -0.95, 0.92, 0.35, 24));
    g.add(box(0.1, 0.03, 0.22, '#8fd3c2', -1.0, 0.96, 0.33), cyl(0.05, 0.1, '#fff', -0.84, 0.99, 0.4, 12));
    g.add(box(1.6, 0.95, 0.55, '#f4f7f8', 2.4, 0.475, -2.0), box(1.64, 0.05, 0.6, '#9fd1c3', 2.4, 0.97, -2.0));
    g.add(windowPane(1.3, 1.5, ['#aee0ff', '#e9f7ff'], 1.9, 2.05, -2.4));
  },

  // a living room: sofa, low table, lamp, window. opts.time: day | night | warm
  home(g, { time = 'day' } = {}) {
    const wall = { day: '#ece3d6', night: '#39406a', warm: '#b9805c' }[time];
    const floor = box(9, 0.1, 8, '#b88a5e', 0, -0.05, 1.5);
    roomShell(g, { floor, wall });
    g.add(box(3.6, 0.02, 2.4, time === 'day' ? '#d9c7ad' : '#7c5a48', 0, 0.011, 0.2));
    const sofaC = { day: '#6f8fb5', night: '#3c4a78', warm: '#c96f4a' }[time];
    const sofa = new THREE.Group();
    sofa.add(soft(2.5, 0.3, 0.95, sofaC, 0, 0.17, 0), soft(2.5, 0.75, 0.28, sofaC, 0, 0.72, -0.42));
    sofa.add(soft(0.28, 0.6, 0.95, sofaC, -1.25, 0.45, 0), soft(0.28, 0.6, 0.95, sofaC, 1.25, 0.45, 0));
    sofa.add(soft(0.5, 0.42, 0.16, '#f1e6cf', -0.78, 0.74, -0.2, 0.07));
    sofa.position.set(0, 0, -1.55);
    g.add(sofa);
    g.add(box(1.3, 0.06, 0.65, '#8a5a3a', 0, 0.42, 0.25), ...[[-0.58, -0.02], [0.58, -0.02], [-0.58, 0.52], [0.58, 0.52]]
      .map(([x, z]) => box(0.06, 0.4, 0.06, '#6f462c', x, 0.2, z)));
    g.add(cyl(0.05, 0.11, '#f4f1ea', 0.35, 0.5, 0.3, 14), box(0.3, 0.02, 0.2, '#31364a', -0.25, 0.46, 0.2));
    g.add(lamp(1.95, -1.7, time === 'night' ? '#ffb46a' : '#ffd9a0', time === 'day' ? 2 : 13));
    const sky = { day: ['#9fd4ff', '#e6f5ff'], night: ['#0b1238', '#27306a'], warm: ['#2a2148', '#c7613c'] }[time];
    g.add(windowPane(1.5, 1.4, sky, -1.6, 2.05, -2.4, time === 'night'));
    g.add(box(0.8, 0.6, 0.03, '#f4f1ea', 0.6, 2.15, -2.37), box(0.7, 0.5, 0.035, '#8fb7a8', 0.6, 2.15, -2.36));
    g.add(cyl(0.2, 0.32, '#c9764f', -2.6, 0.16, -1.7, 14, 0.16), rock(0.42, '#4f9d4b', -2.6, 0.75, -1.7), rock(0.3, '#5fae57', -2.45, 1.15, -1.65));
  },

  // a desk at night, lit by the laptop
  desk(g) {
    roomShell(g, { floor: box(9, 0.1, 8, '#4a3a3a', 0, -0.05, 1.5), wall: '#2c3358' });
    g.add(box(1.9, 0.07, 0.85, '#8a5a3a', 0, 0.76, 0.3), ...[[-0.88, -0.05], [0.88, -0.05], [-0.88, 0.65], [0.88, 0.65]]
      .map(([x, z]) => box(0.07, 0.74, 0.07, '#6f462c', x, 0.37, z)));
    g.add(box(0.62, 0.025, 0.42, '#c9cdd6', 0, 0.81, 0.42));
    const lid = new THREE.Group();
    lid.add(box(0.62, 0.42, 0.02, '#c9cdd6', 0, 0.21, 0), box(0.1, 0.1, 0.004, lit('#dfe8ff', 1.2), 0, 0.22, 0.012));
    lid.position.set(0, 0.82, 0.62);
    lid.rotation.x = 0.3;
    g.add(lid, glow('#9db8ff', 2.6, 0, 1.25, 0.25, 0.45));
    const scr = new THREE.PointLight('#a9c2ff', 2.2, 4, 1.4);
    scr.position.set(0, 1.12, 0.38);
    g.add(scr);
    g.add(cyl(0.05, 0.11, '#ff7a59', 0.62, 0.85, 0.35, 14), box(0.34, 0.03, 0.24, '#f4f1ea', -0.62, 0.81, 0.4), box(0.3, 0.03, 0.22, '#8fd3c2', -0.6, 0.84, 0.38));
    g.add(soft(0.55, 0.9, 0.12, '#3c4a78', 0, 0.85, -0.52), cyl(0.04, 0.5, '#22242c', 0, 0.25, -0.3, 8));
    g.add(windowPane(1.5, 1.4, ['#070b24', '#1c2558'], -1.7, 2.1, -2.4, true));
    g.add(box(1.5, 0.05, 0.3, '#6f462c', 1.7, 1.9, -2.25), box(0.12, 0.3, 0.2, '#ff7a59', 1.3, 2.07, -2.25),
      box(0.1, 0.36, 0.2, '#8fd3c2', 1.44, 2.1, -2.25), box(0.14, 0.26, 0.2, '#f4f1ea', 1.6, 2.05, -2.25));
  },

  // a pavement in front of a dentist's door
  street(g, { name = 'DENTAL' } = {}) {
    g.add(box(30, 0.1, 6, '#d8d2c8', 0, -0.05, 0.5), box(30, 0.12, 8, '#4a4d57', 0, -0.08, 7.4));
    for (let x = -12; x <= 12; x += 2.4) g.add(box(1.2, 0.02, 0.14, '#f4f1ea', x, 0.0, 6.2));
    g.add(box(30, 0.16, 0.2, '#bdb6aa', 0, 0.02, 3.5));
    const f = new THREE.Group();
    f.add(box(7, 6, 1, '#c96f4a', 0, 3, -0.5), box(7.2, 0.3, 1.2, '#f1e6cf', 0, 3.1, -0.45));
    f.add(box(1.25, 2.3, 0.1, '#2f7f6f', 0, 1.15, 0.02), box(0.5, 1.0, 0.02, lit('#cfeee6', 0.7), 0, 1.5, 0.08), cyl(0.03, 0.2, '#f4d35e', 0.45, 1.1, 0.1, 8));
    for (const x of [-2.2, 2.2]) f.add(box(1.5, 1.5, 0.06, lit('#fff0c8', 0.6), x, 1.75, 0.03), box(1.66, 0.12, 0.2, '#f1e6cf', x, 0.94, 0.06));
    for (const x of [-2.2, 0, 2.2]) f.add(box(1.2, 1.3, 0.06, '#7fb4d6', x, 4.4, 0.03), box(1.36, 0.1, 0.16, '#f1e6cf', x, 3.7, 0.06));
    const aw = box(2.0, 0.08, 0.9, '#2f7f6f', 0, 2.55, 0.4);
    aw.rotation.x = 0.28;
    f.add(aw);
    const sg = sign(name, 2.6, 0.55, { bg: '#ffffff', fg: '#2f7f6f' });
    sg.position.set(0, 3.42, 0.17);
    const th = panel(0.5, 0.5, (c, W) => { c.clearRect(0, 0, W, W); tooth(c, W / 2, W / 2, W * 0.7, '#2f7f6f'); });
    th.position.set(-1.05, 3.42, 0.18);
    f.add(sg, th);
    f.position.z = -2;
    g.add(f, box(6, 5, 1, '#e7d7b8', -6.6, 2.5, -2.5), box(6, 7, 1, '#9fb7c9', 6.6, 3.5, -2.5));
    for (const x of [-5.6, -7.6, 5.6, 7.6]) g.add(box(1.1, 1.3, 0.06, '#7fb4d6', x, 2.6, -1.97));
    g.add(tree(-3.9, 0.6, 1.1), tree(4.3, 0.9, 1.25, '#5fae57'));
    g.add(cyl(0.05, 3.2, '#33353d', 2.6, 1.6, 2.4, 8), box(0.5, 0.12, 0.2, '#33353d', 2.45, 3.2, 2.4));
  },

  // a small soccer pitch with one goal
  field(g) {
    g.add(box(60, 0.1, 60, '#58a653', 0, -0.05, -5));
    for (let z = -20; z <= 8; z += 4) g.add(box(60, 0.012, 2, '#63b35d', 0, 0.004, z));
    const w = '#f4f6f2';
    g.add(box(11, 0.014, 0.1, w, 0, 0.01, -4), box(0.1, 0.014, 4, w, -5.5, 0.01, -2), box(0.1, 0.014, 4, w, 5.5, 0.01, -2), box(11, 0.014, 0.1, w, 0, 0.01, 0));
    const goal = new THREE.Group();
    goal.add(cyl(0.06, 2, w, -2.2, 1, 0, 10), cyl(0.06, 2, w, 2.2, 1, 0, 10));
    const bar = cyl(0.06, 4.5, w, 0, 2, 0, 10);
    bar.rotation.z = Math.PI / 2;
    goal.add(bar);
    const net = panel(4.4, 2, (c, W, H) => {
      c.clearRect(0, 0, W, H);
      c.strokeStyle = 'rgba(255,255,255,.75)';
      c.lineWidth = 3;
      for (let x = 0; x <= W; x += W / 22) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
      for (let y = 0; y <= H; y += H / 10) { c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }
    }, { px: 128 });
    net.position.set(0, 1, -0.7);
    net.material.side = THREE.DoubleSide;
    goal.add(net);
    goal.position.set(0, 0, -4.2);
    g.add(goal);
    for (let x = -14; x <= 14; x += 2.8) g.add(tree(x, -11 - (x * 7 % 3), 1.5 + ((x * 13) % 5) / 10, x % 2 ? '#4f9d4b' : '#458f45'));
    g.add(box(40, 0.9, 0.08, '#e9e2d2', 0, 0.45, -9));
    g.add(cyl(0.025, 1.4, w, -5.5, 0.7, 0, 6), box(0.4, 0.26, 0.02, '#ff7a59', -5.28, 1.25, 0));
    g.add(glow('#ffd28a', 26, -9, 4.5, -30, 0.8));
  },
};

// ---------- people ----------

const HAIR = {
  short(h, m) { h.add(put(new THREE.SphereGeometry(0.285, 28, 18, 0, TAU, 0, 1.55), m, 0, 0, 0)); },
  bun(h, m) { HAIR.short(h, m); h.add(ball(0.15, m, 0, 0.36, 0.0)); },
  bob(h, m) { h.add(put(new THREE.SphereGeometry(0.295, 28, 18, 0, TAU, 0, 2.15), m, 0, 0.0, -0.02)); },
};

export class Actor {
  constructor(look = {}) {
    const L = { skin: '#c98d62', hair: '#2e211b', top: '#3f7d5a', pants: '#27304a', shoes: '#f2f2f2', hairStyle: 'short', scale: 1, ...look };
    const skin = mat(L.skin, { roughness: 0.75 }), top = mat(L.top), pants = mat(L.pants), shoe = mat(L.shoes), hair = mat(L.hair, { roughness: 0.95 });
    this.root = new THREE.Group();
    this.root.scale.setScalar(0.82 * L.scale);
    this.body = new THREE.Group();
    this.root.add(this.body);
    this.torso = new THREE.Group();
    this.torso.position.y = 0.84;
    this.body.add(this.torso);
    const chest = cap(0.2, 0.34, top, 0, 0.36, 0);
    chest.scale.set(1.14, 1, 0.84);
    this.torso.add(chest, cyl(0.07, 0.1, skin, 0, 0.76, 0, 12));
    if (L.coat) { const c = cap(0.215, 0.4, mat(L.coat), 0, 0.33, -0.01); c.scale.set(1.14, 1, 0.84); this.torso.add(c); }

    this.head = new THREE.Group();
    this.head.position.y = 0.83;
    this.torso.add(this.head);
    const skull = new THREE.Group();
    skull.position.y = 0.22;
    this.head.add(skull);
    skull.add(ball(0.27, skin, 0, 0, 0));
    const hg = new THREE.Group();
    hg.rotation.set(-0.36, 0, 0.2);   // a side-swept fringe
    (HAIR[L.hairStyle] || HAIR.short)(hg, hair);
    skull.add(hg);
    const dark = mat('#1d1512', { roughness: 0.4 });
    this.eyes = [-1, 1].map((s) => {
      const e = ball(0.03, dark, s * 0.095, 0.02, 0.245);
      e.castShadow = false;
      e.add(put(new THREE.SphereGeometry(0.009, 8, 8), lit('#fff', 1), 0.008, 0.012, 0.024));
      skull.add(e);
      return e;
    });
    const blush = mat(new THREE.Color(L.skin).lerp(new THREE.Color('#ff6a5c'), 0.38));
    for (const s of [-1, 1]) {
      const ch = ball(0.04, blush, s * 0.155, -0.055, 0.2);
      ch.scale.set(1, 0.7, 0.35);
      ch.rotation.y = s * 0.65;
      skull.add(ch, ball(0.055, skin, s * 0.268, -0.02, 0));
    }
    if (!L.mask) skull.add(ball(0.03, mat(new THREE.Color(L.skin).multiplyScalar(0.88)), 0, -0.035, 0.27));
    const mk = (o) => { o.castShadow = false; o.visible = false; skull.add(o); return o; };
    const flat = ball(0.03, dark, 0, -0.105, 0.248);
    flat.scale.set(1.5, 0.3, 0.4);
    const smile = put(new THREE.TorusGeometry(0.055, 0.011, 8, 18, Math.PI), dark, 0, -0.075, 0.25);
    smile.rotation.z = Math.PI;
    const oh = ball(0.04, dark, 0, -0.11, 0.24);
    oh.scale.set(1, 1.15, 0.5);
    this.mouths = { neutral: mk(flat), smile: mk(smile), o: mk(oh) };
    if (L.mask) skull.add(soft(0.3, 0.17, 0.1, '#bfe3f0', 0, -0.09, 0.225, 0.04));

    const limb = (x, y, r, l1, l2, m1, m2, end) => {
      const a = new THREE.Group(), b = new THREE.Group();
      a.position.set(x, y, 0);
      a.add(cap(r, l1, m1, 0, -(l1 / 2 + r * 0.6), 0));
      b.position.y = -(l1 + r * 1.2);
      b.add(cap(r * 0.93, l2, m2, 0, -(l2 / 2 + r * 0.5), 0));
      end.position.y = -(l2 + r * 1.3);
      b.add(end);
      a.add(b);
      return [a, b];
    };
    this.sh = []; this.el = []; this.hip = []; this.knee = []; this.hands = [];
    for (const s of [-1, 1]) {
      const hand = ball(0.082, skin, 0, 0, 0);
      const [a, b] = limb(s * 0.255, 0.62, 0.07, 0.2, 0.2, top, L.sleeves === 'short' ? skin : top, hand);
      this.torso.add(a);
      this.sh.push(a); this.el.push(b); this.hands.push(hand);
      const foot = new THREE.Group();
      const sh = cap(0.085, 0.14, shoe, 0, -0.02, 0.07);
      sh.rotation.x = Math.PI / 2;
      sh.scale.set(1.05, 1, 0.8);
      foot.add(sh);
      const [h, k] = limb(s * 0.105, 0.84, 0.092, 0.27, 0.27, pants, pants, foot);
      this.body.add(h);
      this.hip.push(h); this.knee.push(k);
    }
    if (L.holds === 'phone') {
      const ph = new THREE.Group();
      ph.add(box(0.1, 0.19, 0.014, '#1d1f27', 0, 0, 0), box(0.085, 0.165, 0.004, lit('#dff3ff', 1.3), 0, 0, 0.009));
      ph.position.set(0, -0.05, 0.1);
      ph.rotation.x = -1.0;
      this.hands[1].add(ph);
    }
    this.setMouth(L.mouth || 'neutral');
  }
  setMouth(name) { for (const k in this.mouths) this.mouths[k].visible = k === name; }

  // angles in radians, "forward" positive for hips, shoulders and elbows
  set(p) {
    const d = { hip: [0, 0], knee: [0, 0], sh: [0.05, 0.05], out: [0.1, 0.1], el: [0.15, 0.15], fold: [0, 0], lean: 0, turn: 0, nod: 0, tilt: 0, y: 0, ...p };
    for (const i of [0, 1]) {
      const s = i ? 1 : -1;
      this.hip[i].rotation.x = -d.hip[i];
      this.knee[i].rotation.x = d.knee[i];
      this.sh[i].rotation.x = -d.sh[i];
      this.sh[i].rotation.z = s * d.out[i];
      this.el[i].rotation.x = -d.el[i];
      this.el[i].rotation.z = s * d.fold[i];
    }
    this.torso.rotation.x = d.lean;
    this.head.rotation.set(d.nod, d.turn, d.tilt);
    this.body.position.y = d.y;
  }

  pose(name, t, a = {}) {
    const br = Math.sin(t * 1.9) * 0.012;
    const blink = (t * 0.37 + 0.4 + (a.seed || 0)) % 1 < 0.035 ? 0.1 : 1;
    this.eyes.forEach((e) => e.scale.y = blink);
    const P = {
      stand: () => ({ y: br, nod: br }),
      walk: () => {
        const ph = t * (a.speed || 1.7) * TAU, s = Math.sin(ph), A = 0.6;
        return { hip: [A * s, -A * s], knee: [Math.max(0, -Math.cos(ph)) * 0.75, Math.max(0, Math.cos(ph)) * 0.75], sh: [-0.5 * s, 0.5 * s],
          el: [0.35, 0.35], y: Math.abs(Math.cos(ph)) * 0.035, lean: 0.06 };
      },
      run: () => {
        const ph = t * (a.speed || 2.6) * TAU, s = Math.sin(ph), A = 0.95;
        return { hip: [A * s, -A * s], knee: [0.3 + Math.max(0, -Math.cos(ph)) * 1.3, 0.3 + Math.max(0, Math.cos(ph)) * 1.3], sh: [-0.9 * s, 0.9 * s],
          el: [1.4, 1.4], y: Math.abs(Math.cos(ph)) * 0.07, lean: 0.22 };
      },
      sit: () => ({ hip: [1.5, 1.5], knee: [1.5, 1.5], sh: [0.35, 0.35], el: [0.7, 0.7], y: -0.36 + br, nod: a.nod || 0 }),
      recline: () => ({ hip: [1.4, 1.4], knee: [0.12, 0.12], sh: [0.5, 0.5], el: [0.75, 0.75], y: 0.06, lean: -0.42, nod: 0.12 + br }),
      phone: () => ({ sh: [0.05, 0.75], el: [0.15, 1.75], out: [0.1, -0.12], nod: 0.32 + br, y: br }),
      sitphone: () => ({ hip: [1.5, 1.5], knee: [1.5, 1.5], sh: [0.35, 0.8], el: [0.7, 1.7], out: [0.1, -0.12], y: -0.36 + br, nod: 0.3 }),
      type: () => ({ hip: [1.5, 1.5], knee: [1.5, 1.5], sh: [0.75, 0.75], el: [1.0 + Math.sin(t * 9) * 0.05, 1.0 + Math.cos(t * 11) * 0.05], out: [-0.1, -0.1], y: -0.36, lean: 0.16, nod: 0.25 }),
      facepalm: () => {
        const k = ease(clamp01(t / 0.45));
        return { hip: [1.5, 1.5], knee: [1.5, 1.5], sh: [lerp(0.35, 1.85, k), lerp(0.35, 1.85, k)], el: [lerp(0.7, 1.25, k), lerp(0.7, 1.25, k)],
          fold: [-0.5 * k, -0.5 * k], y: -0.36 + br, lean: 0.16 * k, nod: 0.3 * k + Math.sin(t * 2.2) * 0.04 };
      },
      cheer: () => {
        const b = Math.abs(Math.sin(t * 6.5));
        return { sh: [2.75, 2.75], el: [0.25, 0.25], out: [0.45, 0.45], y: b * 0.11, hip: [0.1 * b, 0.1 * b], knee: [0.25 * (1 - b), 0.25 * (1 - b)], nod: -0.18 };
      },
      tool: () => ({ sh: [0.9, 0.1], el: [1.3 + Math.sin(t * 3) * 0.06, 0.2], out: [-0.25, 0.1], nod: 0.35, lean: 0.14, y: br }),
      kick: () => {
        const k = clamp01((t - (a.kickAt || 0.6)) / 0.22), sw = Math.sin(k * Math.PI);
        return { hip: [0.1, -0.5 + 1.6 * ease(k)], knee: [0.1, 0.9 * (1 - k)], sh: [0.5 * sw, -0.5], el: [0.6, 0.6], lean: 0.1 - 0.2 * sw, y: 0.02 * sw };
      },
    };
    this.set((P[name] || P.stand)());
  }
}

// ---------- the stage ----------

export class World {
  constructor(canvas) {
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
    r.setSize(1080, 1920, false);
    r.shadowMap.enabled = true;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.toneMappingExposure = 1.05;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(36, 1080 / 1920, 0.1, 200);
    this.hemi = new THREE.HemisphereLight('#fff', '#888', 1);
    this.key = new THREE.DirectionalLight('#fff', 2);
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(2048, 2048);
    this.key.shadow.radius = 5;
    this.key.shadow.bias = -0.0006;
    this.key.shadow.normalBias = 0.03;
    Object.assign(this.key.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 0.5, far: 40 });
    this.fill = new THREE.DirectionalLight('#fff', 0.5);   // a soft light from the camera, so faces always read
    this.scene.add(this.hemi, this.key, this.key.target, this.fill, this.fill.target);
    this.skies = {};
    this.shots = [];
  }
  sky(mood) {
    if (!this.skies[mood]) {
      const c = document.createElement('canvas');
      c.width = 4; c.height = 256;
      const g = c.getContext('2d'), gr = g.createLinearGradient(0, 0, 0, 256);
      gr.addColorStop(0, MOODS[mood].sky[0]); gr.addColorStop(1, MOODS[mood].sky[1]);
      g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
      const t = new THREE.CanvasTexture(c);
      t.colorSpace = THREE.SRGBColorSpace;
      this.skies[mood] = t;
    }
    return this.skies[mood];
  }
  add(shot) {
    const g = new THREE.Group();
    g.visible = false;
    if (shot.set) SETS[shot.set](g, shot.opts || {});
    const actors = (shot.actors || []).map((spec) => {
      const a = new Actor(spec.look);
      g.add(a.root);
      return { a, spec };
    });
    const props = (shot.props || []).map((spec) => {
      const o = spec.kind === 'ball' ? rock(0.13, '#f7f7f2', 0, 0, 0, 1) : box(0.2, 0.2, 0.2, '#fff', 0, 0, 0);
      g.add(o);
      return { o, spec };
    });
    this.scene.add(g);
    this.shots.push({ ...shot, g, actors, props });
  }
  draw(t) {
    const shot = this.shots.find((s) => t >= s.t0 && t < s.t1) || this.shots[this.shots.length - 1];
    for (const s of this.shots) s.g.visible = s === shot;
    const m = MOODS[shot.mood || 'day'];
    this.scene.background = this.sky(shot.mood || 'day');
    this.scene.fog = new THREE.Fog(m.fog[0], m.fog[1], m.fog[2]);
    this.hemi.color.set(m.hemi[0]); this.hemi.groundColor.set(m.hemi[1]); this.hemi.intensity = m.hemi[2];
    this.key.color.set(m.key[0]); this.key.intensity = m.key[1]; this.key.position.set(...m.key[2]);
    const lt = t - shot.t0, k = clamp01(lt / (shot.t1 - shot.t0));
    const v = (a, b) => (b ? a.map((x, i) => lerp(x, b[i], k)) : a);
    const c = shot.cam || { pos: [0, 1.5, 6], look: [0, 1, 0] };
    this.camera.fov = lerp(c.fov || 36, (c.to && c.to.fov) || c.fov || 36, k);
    this.camera.position.set(...v(c.pos, c.to && c.to.pos));
    this.camera.lookAt(...v(c.look, c.to && c.to.look));
    this.camera.updateProjectionMatrix();
    this.fill.position.copy(this.camera.position);
    this.fill.target.position.set(...c.look);
    this.fill.color.set(m.hemi[0]);
    this.fill.intensity = m.fill ?? 0.5;
    for (const { a, spec } of shot.actors) {
      const kk = clamp01((lt - (spec.wait || 0)) / Math.max(0.01, (spec.over || shot.t1 - shot.t0) - (spec.wait || 0)));
      const at = spec.at || [0, 0, 0], p = spec.to ? at.map((x, i) => lerp(x, spec.to[i], kk)) : at;
      a.root.position.set(...p);
      a.root.rotation.y = lerp(spec.ry || 0, spec.ryTo ?? (spec.ry || 0), ease(kk)) * Math.PI / 180;
      const moving = !spec.to || kk < 1;
      a.pose(moving ? spec.pose : (spec.then || 'stand'), lt + (spec.seed || 0) * 3, spec);
      const mouth = spec.mouthAt && lt >= spec.mouthAt[0] ? spec.mouthAt[1] : (spec.look && spec.look.mouth) || 'neutral';
      a.setMouth(mouth);
    }
    for (const { o, spec } of shot.props) {
      const kk = clamp01((lt - (spec.wait || 0)) / Math.max(0.01, spec.over || 1));
      const p = spec.to ? spec.at.map((x, i) => lerp(x, spec.to[i], kk)) : spec.at;
      o.position.set(p[0], p[1] + (spec.arc || 0) * Math.sin(kk * Math.PI), p[2]);
      o.rotation.set(kk * 9, kk * 5, 0);
    }
    this.renderer.render(this.scene, this.camera);
  }
}
