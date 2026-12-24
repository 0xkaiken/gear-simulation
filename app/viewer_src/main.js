import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { W, COMMON, LINE_VS, LINE_FS, FRAG_HEAD } from './shaders.js';
import { MAPS, table } from './maps.js';
import { unpack, toFloat, half, skin } from './data.js';

const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
// name, unit, colour map, group, short explanation
const FIELDS = {
  HV: ['Hardness', 'HV', 'steel', 'Hardening'], M: ['Martensite', '%', 'steel', 'Hardening'], B: ['Bainite', '%', 'steel', 'Hardening'], FP: ['New ferrite + pearlite', '%', 'steel', 'Hardening'], A: ['Retained austenite', '%', 'steel', 'Hardening'],
  grain: ['Austenite grain (estimate)', 'µm', 'steel', 'Hardening'], Tmax: ['Peak temperature', '°C', 'heat', 'Heat'],
  d0: ['Displacement, total', 'µm', 'steel', 'Shape'], d1: ['Radial displacement', 'µm', 'bluered', 'Shape'], d2: ['Axial displacement', 'µm', 'bluered', 'Shape'], d3: ['Circumferential displacement', 'µm', 'bluered', 'Shape'],
  mises: ['von Mises stress', 'MPa', 'steel', 'Residual stress'], hoop: ['Hoop stress', 'MPa', 'bluered', 'Residual stress'], axial: ['Axial stress', 'MPa', 'bluered', 'Residual stress'], radial: ['Radial stress', 'MPa', 'bluered', 'Residual stress'], peeq: ['Plastic strain', '%', 'steel', 'Residual stress'],
  steel: ['Plain steel', '', 'viridis', 'Look'],
};
let D = null, args = {}, token = null, dirty = true, tab = 'result';
const S = { field: 'HV', map: null, bands: 0, lo: null, hi: null, scale: 150, show: 'ring', wedge: 0, top: 0, bot: 0, col: 0, mesh: false, ghost: false, dims: false, holes: true, other: false, machine: true, spin: false, flip: false, look: 'glow', gap: 0, t: 0, play: false, speed: 5, built: 0, probe: false, iso: true };

// --- scene ------------------------------------------------------------------------------------------
if (!document.createElement('canvas').getContext('webgl2')) { $('#wait').textContent = 'The 3D view needs WebGL 2. Use a current Edge or Chrome and switch on hardware acceleration.'; }
const canvas = $('#c'), R3 = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, 5, 30000), orbit = new OrbitControls(cam, canvas);
orbit.enableDamping = true; orbit.dampingFactor = .12; orbit.addEventListener('change', () => dirty = true); orbit.zoomToCursor = true;
const pm = new THREE.PMREMGenerator(R3); scene.environment = pm.fromScene(new RoomEnvironment(), .03).texture; scene.environmentIntensity = .55;
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(900, 1500, 700); const rim = new THREE.DirectionalLight(0xa9c7ff, 1.1); rim.position.set(-1200, 500, -900); scene.add(key, rim);
const root = new THREE.Group(), ringG = new THREE.Group(), toolG = new THREE.Group(), deco = new THREE.Group(), bench = new THREE.Group(); scene.add(root); root.add(ringG, toolG, deco, bench);
const bg = (() => { const c = document.createElement('canvas'); c.width = 4; c.height = 256; const g = c.getContext('2d'), l = g.createLinearGradient(0, 0, 0, 256); l.addColorStop(0, '#39424d'); l.addColorStop(.55, '#20262d'); l.addColorStop(1, '#14181d'); g.fillStyle = l; g.fillRect(0, 0, 4, 256); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; })(); scene.background = bg;
const composer = new EffectComposer(R3, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 })), bloom = new UnrealBloomPass(new THREE.Vector2(4, 4), .5, .5, 1.6); composer.addPass(new RenderPass(scene, cam)); composer.addPass(bloom); composer.addPass(new OutputPass());

const blank = () => tex(new Float32Array(4), 1, 1, THREE.RGBAFormat, THREE.FloatType);
function tex(a, w, h, f, t) { const x = new THREE.DataTexture(a, w, h, f, t); x.minFilter = x.magFilter = THREE.NearestFilter; x.unpackAlignment = 1; x.needsUpdate = true; return x; }
function scalar(a) { const h = Math.ceil(a.length / W), isH = a instanceof Uint16Array, b = new (isH ? Uint16Array : Float32Array)(W * h); b.set(a); return tex(b, W, h, THREE.RedFormat, isH ? THREE.HalfFloatType : THREE.FloatType); }
function vec3tex(a) { const n = a.length / 3, h = Math.ceil(n / W), b = new Float32Array(W * h * 4); for (let i = 0; i < n; i++) { b[4 * i] = a[3 * i]; b[4 * i + 1] = a[3 * i + 1]; b[4 * i + 2] = a[3 * i + 2]; } return tex(b, W, h, THREE.RGBAFormat, THREE.FloatType); }
const U = { uBasis: { value: blank() }, uCoef: { value: blank() }, uF: { value: blank() }, uT1: { value: blank() }, uT2: { value: blank() }, uHv1: { value: blank() }, uOx: { value: blank() }, uTemper: { value: blank() },
  uN: { value: 1 }, uR: { value: 0 }, uKind: { value: 0 }, uComp: { value: 0 }, uScale: { value: 0 }, uFr1: { value: 0 }, uFr2: { value: 0 }, uHv0: { value: 275 }, uTemperOn: { value: 0 }, uAmb: { value: 25 },
  uMap: { value: null }, uLo: { value: 0 }, uHi: { value: 1 }, uBands: { value: 0 }, uIso: { value: -1 }, uFlat: { value: 1 }, uGlow: { value: 0 } };
const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: .6, roughness: .56, side: THREE.DoubleSide });
mat.onBeforeCompile = s => {
  Object.assign(s.uniforms, U);
  s.vertexShader = s.vertexShader.replace('#include <common>', COMMON.replace(/precision[^;]+;\s*/g, '') + '\n#include <common>').replace('#include <begin_vertex>', 'vec3 transformed = position + fields(position);');
  s.fragmentShader = s.fragmentShader.replace('#include <common>', FRAG_HEAD + '\n#include <common>')
    .replace('#include <color_fragment>', 'diffuseColor.rgb = pow(oxide(vOx), vec3(2.2));')
    .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(roughness, .72, smoothstep(300.0, 600.0, vOx));').replace('#include <metalnessmap_fragment>', 'float metalnessFactor = metalness * (1.0 - .55 * smoothstep(300.0, 600.0, vOx));')
    .replace('#include <opaque_fragment>', `
      if (uFlat > 0.5 && uKind > 0) {
        vec3 V = normalize(vViewPosition); float l = 0.74 + 0.30 * max(dot(normal, normalize(vec3(0.25, 0.45, 0.86))), 0.0) ; float sp = pow(max(dot(reflect(-V, normal), normalize(vec3(0.3, 0.6, 0.75))), 0.0), 40.0) * 0.10;
        vec3 c = vOk > 0.5 ? cmap(vVal) : vec3(0.42, 0.45, 0.49);
        if (uIso > 0.0 && vOk > 0.5) { float w = fwidth(vVal); c = mix(vec3(1.0), c, smoothstep(0.7, 1.7, abs(vVal - uIso) / max(w, 1e-6))); }
        gl_FragColor = vec4(c * l + sp, 1.0);
      } else { outgoingLight += uGlow * glow(vTemp); gl_FragColor = vec4(outgoingLight, 1.0); }`)
    .replace('#include <colorspace_fragment>', 'if (!(uFlat > 0.5 && uKind > 0)) gl_FragColor = linearToOutputTexel(gl_FragColor);');
};
const lineMat = (col, a, sc) => new THREE.ShaderMaterial({ vertexShader: LINE_VS.replace('instanceMatrix4()', 'im').replace('void main(){', 'attribute mat4 im; void main(){'), fragmentShader: LINE_FS, uniforms: { ...U, ...(sc === undefined ? {} : { uScale: { value: sc } }), uCol: { value: new THREE.Color(col) }, uAlpha: { value: a } }, transparent: true, depthWrite: false });
const LM = { mesh: lineMat('#0b0f14', .34), feat: lineMat('#05080b', .8), ghost: lineMat('#ffffff', .55, 0) };

// --- ring -------------------------------------------------------------------------------------------
let ring = null, rings = [], parts = [];
const shown = () => { const z = D.z, o = []; if (S.show === 'pitch') return [0]; if (S.show === 'five') return [z - 2, z - 1, 0, 1, 2]; const w = S.wedge; for (let p = 0; p < z; p++) { const q = (p + Math.floor(w / 2) + z) % z; if (q >= w) o.push(p); } return o; };
const around = () => tab === 'process' ? S.gap : 0;
function build() {
  if (!D) return; ringG.clear(); const h = D.head, nl = h.z.length - 1, c1 = S.show === 'pitch' ? S.col : 0;
  const s = skin(D, (l, c) => l >= S.top && l < nl - S.bot && c >= c1), list = shown().map(p => S.show === 'ring' ? p : (p + around() + D.z) % D.z), n = list.length;
  const attr = (x, k) => new THREE.Float32BufferAttribute(x, k), P3 = attr(s.pos, 3), N3 = attr(s.nr, 3), An = attr(s.nid, 1), Am = attr(s.mir, 1), M = new THREE.Matrix4(); parts = [];
  // the two cut planes of a pitch are drawn only where the next pitch is missing, so no seams show
  const has = new Set(list), part = L => { const q = { list: L, st: new THREE.InstancedBufferAttribute(new Float32Array(4 * Math.max(L.length, 1)), 4), im: new Float32Array(16 * Math.max(L.length, 1)) }; L.forEach((p, i) => M.makeRotationZ(-p * D.alpha).toArray(q.im, 16 * i)); parts.push(q); return q; };
  const mesh = (idx, q) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', P3); g.setAttribute('normal', N3); g.setAttribute('aNid', An); g.setAttribute('aMir', Am); g.setAttribute('iSt', q.st); g.setIndex(idx); const o = new THREE.InstancedMesh(g, mat, q.list.length); o.instanceMatrix.array.set(q.im.subarray(0, 16 * q.list.length)); o.frustumCulled = false; o.userData.list = q.list; if (q.list.length) ringG.add(o); return o; };
  const line = (L, m, vis, q) => { const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', attr(L.pos, 3)); g.setAttribute('aNid', attr(L.nid, 1)); g.setAttribute('aMir', attr(L.mir, 1)); g.setAttribute('iSt', q.st); g.setAttribute('im', new THREE.InstancedBufferAttribute(q.im, 16)); g.instanceCount = q.list.length; const o = new THREE.LineSegments(g, m); o.frustumCulled = false; o.visible = vis; o.renderOrder = 2; if (q.list.length) ringG.add(o); return o; };
  const all = part(list), eL = part(list.filter(p => !has.has((p - 1 + D.z) % D.z))), eR = part(list.filter(p => !has.has((p + 1) % D.z)));
  rings = [mesh(s.idx, all), mesh(s.idxL, eL), mesh(s.idxR, eR)]; ring = rings[0]; line(s.cutL, LM.feat, true, eL); line(s.cutR, LM.feat, true, eR);
  ringG.userData = { mesh: line(s.mesh, LM.mesh, S.mesh, all), feat: line(s.feat, LM.feat, true, all), ghost: line(s.feat, LM.ghost, S.ghost, all) };
  states(); $('#stat').textContent = `${(h.info.cells * D.z).toLocaleString('en')} cells in the ring`; dirty = true;
}
/** State of every pitch: which of its two gaps came first and what has happened so far. */
function states() {
  if (!D || !ring) return; const z = D.z, one = D.head.kind === 'heat', geo = D.head.kind === 'geometry', pr = tab === 'process';
  for (const { list, st: { array: a } } of parts) list.forEach((p, i) => {
    const L = p, R = (p + 1) % z, rk = D.a.ranks || null, rl = rk ? rk[L] : L, rr = rk ? rk[R] : R, first = Math.min(rl, rr), second = Math.max(rl, rr), now = pr ? S.gap : tab === 'build' ? S.built : z; let st, cur = 0, fin = rr === second ? 1 : 0;
    const k = rk && pr ? rk[S.gap] : now;                      // S.gap is a place on the ring, k its turn
    if (geo) st = 0;
    else if (one) { const near = p === 0 || p === z - 1; fin = p === 0 ? 0 : 1; cur = fin; st = !near ? 0 : pr ? 1 : 4; }
    else if (!pr) st = tab === 'build' ? (second < now ? 4 : 0) : 4;
    else if (k < first) st = 0; else if (k === first) { st = 1; cur = rr === first ? 1 : 0; } else if (k < second) { st = 2; cur = rr === first ? 1 : 0; } else if (k === second) { st = 3; cur = rr === second ? 1 : 0; } else st = 4;
    a.set([p, st, cur, fin], 4 * i);
  });
  for (const q of parts) q.st.needsUpdate = true;
  if (D.a.cU) { const { cU, cM, ranks } = D.a, Rn = cU.shape[1], C = D.coef; C.fill(0); const lim = tab === 'build' ? S.built : z;
    for (let j = 0; j < z; j++) { const r0 = ranks[j], r1 = ranks[(j + 1) % z]; if (Math.max(r0, r1) >= lim) continue; const src = r0 > r1 ? cU : cM; for (let p = 0; p < z; p++) { const q = ((p - j + z) % z) * Rn; for (let r = 0; r < Rn; r++) C[p * Rn + r] += src[q + r]; } }
    U.uCoef.value.needsUpdate = true; U.uTemperOn.value = D.a.temper && lim >= z ? 1 : 0; }
  dirty = true;
}
function values(f) {                                              // range of a field over the whole ring
  if (D.rng[f]) return D.rng[f]; let lo = Infinity, hi = -Infinity;
  if (f[0] === 'd' && f.length === 2) {
    const { cU, B } = D.a, Rn = cU.shape[1], n = D.n, keepTab = tab; tab = 'result'; states(); tab = keepTab; const C = D.coef.slice(), c = +f[1], step = 1;
    for (let p = 0; p < D.z; p += Math.max(1, Math.floor(D.z / 24))) for (let i = 0; i < n; i += step) { let x = 0, y = 0, q = 0; for (let r = 0; r < Rn; r++) { const w = C[p * Rn + r], o = 3 * (r * n + i); x += w * B[o]; y += w * B[o + 1]; q += w * B[o + 2]; } if (D.a.temper) { x += D.a.temper[3 * i]; y += D.a.temper[3 * i + 1]; q += D.a.temper[3 * i + 2]; } const v = 1e3 * (c === 0 ? Math.hypot(x, y, q) : c === 1 ? x : c === 2 ? q : y); if (v < lo) lo = v; if (v > hi) hi = v; }
    states();
  } else for (const v of D.a['f_' + f]) { const x = half(v); if (x < lo) lo = x; if (x > hi) hi = x; }
  return D.rng[f] = [lo, hi];
}
const nice = (v, up) => { if (!v) return 0; const m = 10 ** (Math.floor(Math.log10(Math.abs(v))) - 1); return (up ? Math.ceil(v / m) : Math.floor(v / m)) * m; };
let cur = { name: '', unit: '', lo: 0, hi: 1, on: false };
function paint() {                                                // choose what the colours mean
  if (!D) return; const geo = D.head.kind === 'geometry'; let f = S.field, map, lo, hi, kind = 0, iso = -1;
  if (tab === 'process') { f = S.look === 'hard' ? 'hard' : S.look === 'glow' ? 'steel' : 'temp'; }
  if (geo || f === 'steel') { cur = { on: false }; }
  else if (f === 'temp') { kind = 3; map = 'heat'; lo = 20; hi = Math.ceil(D.Tpeak / 50) * 50; cur = { name: 'Temperature', unit: '°C', on: true }; }
  else { const id = f === 'hard' ? 'HV' : f, d = FIELDS[id]; [lo, hi] = values(id); lo = nice(lo, false); hi = nice(hi, true); map = d[2]; if (map === 'bluered') { const m = Math.max(Math.abs(lo), Math.abs(hi)); lo = -m; hi = m; } if (hi <= lo) hi = lo + 1; cur = { name: f === 'hard' ? 'Hardness so far' : d[0], unit: d[1], on: true };
    if (id[0] === 'd' && id.length === 2) { kind = 2; U.uComp.value = +id[1]; } else { kind = f === 'hard' ? 4 : 1; if (D.fieldTex !== id) { U.uF.value.dispose(); U.uF.value = scalar(D.a['f_' + id]); D.fieldTex = id; } }
    if (id === 'HV' && S.iso && args.limit) iso = args.limit; }
  if (S.lo !== null && kind) lo = S.lo; if (S.hi !== null && kind) hi = S.hi; if (S.map && kind) map = S.map;
  U.uKind.value = kind; U.uLo.value = lo ?? 0; U.uHi.value = hi ?? 1; U.uBands.value = S.bands; U.uIso.value = iso; cur.lo = lo; cur.hi = hi; cur.map = map; cur.iso = iso;
  const real = !kind; U.uFlat.value = real ? 0 : 1; U.uGlow.value = tab === 'process' && S.look === 'glow' ? 1 : 0; D.real = real; R3.toneMapping = real ? THREE.ACESFilmicToneMapping : THREE.NoToneMapping; mat.needsUpdate = true;
  if (map) { const t = tex(table(map), 256, 1, THREE.RGBAFormat, THREE.UnsignedByteType); t.magFilter = t.minFilter = THREE.LinearFilter; U.uMap.value?.dispose(); U.uMap.value = t; }
  U.uScale.value = tab === 'process' || !D.a.cU ? 0 : S.scale; U.uR.value = D.a.cU && tab !== 'process' ? D.a.cU.shape[1] : 0; LM.ghost.uniforms.uScale.value = 0; const ink = real ? .38 : .75; LM.feat.uniforms.uAlpha.value = ink; legend(); dirty = true;
}
function legend() {
  $('#legend').hidden = !cur.on; if (!cur.on) return; const c = $('#bar'), g = c.getContext('2d'), t = table(cur.map), n = S.bands; c.width = 14; c.height = 220;
  for (let y = 0; y < 220; y++) { let x = 1 - y / 219; if (n) x = (Math.min(Math.floor(x * n), n - 1) + .5) / n; const i = 4 * Math.round(x * 255); g.fillStyle = `rgb(${t[i]},${t[i + 1]},${t[i + 2]})`; g.fillRect(0, y, 14, 1); }
  $('#lname').textContent = cur.name; $('#lunit').textContent = cur.unit; const k = 5; $('#ticks').innerHTML = [...Array(k + 1)].map((_, i) => `<span style="top:${100 * i / k}%">${fmt(cur.hi - (cur.hi - cur.lo) * i / k)}</span>`).join('');
  $('#lnote').textContent = cur.iso > 0 ? `White line: ${cur.iso} HV` : '';
}
const fmt = v => { const a = Math.abs(v); return (a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : a >= 1 ? v.toFixed(2) : v === 0 ? '0' : v.toFixed(3)).replace('-', '−'); };

// --- machine: coil, spray, table (drawn, sizes of coil and gap from the inputs) ------------------------
let coil, spray, sprayN = 420, head;
function machine() {
  toolG.clear(); bench.clear(); deco.clear(); const h = D.head, P = h.process || {}, inn = h.internal, s = inn ? -1 : 1;         // s: direction out of the gap
  const L = P.coil_length || 20, gap = Math.max(P.air_gap || 2, .8), prof = h.profile, cov = P.coverage || .85, n = Math.max(4, Math.floor(prof.length * cov));
  // copper loop: the tooth-gap profile moved into the gap by the air gap
  const off = d => prof.slice(0, n).map((q, i) => { const a = prof[Math.max(i - 1, 0)], b = prof[Math.min(i + 1, prof.length - 1)], tx = b[0] - a[0], ty = b[1] - a[1], l = Math.hypot(tx, ty); let nx = -ty / l, ny = tx / l; if (ny * s < 0 && i < 3 || i >= 3 && nx > 0) { nx = -nx; ny = -ny; } return [Math.max(q[0] + nx * d, 0), q[1] + ny * d]; }).filter((q, i, A) => i === 0 || q[0] > A[i - 1][0] - .02);
  const outer = off(gap), th = Math.min(3.2, h.ring.module * .22), inner = off(gap + th), sh = new THREE.Shape(); const V = [...outer.map(q => [-q[0], q[1]]).reverse(), ...outer, ...inner.slice().reverse(), ...inner.map(q => [-q[0], q[1]])];
  V.forEach((q, i) => i ? sh.lineTo(q[0], q[1]) : sh.moveTo(q[0], q[1]));
  const cu = new THREE.MeshStandardMaterial({ color: 0xc8744a, metalness: 1, roughness: .46 }), dark = new THREE.MeshStandardMaterial({ color: 0x3a4048, metalness: .4, roughness: .6 }), st = new THREE.MeshStandardMaterial({ color: 0x8c949e, metalness: .9, roughness: .35 });
  coil = new THREE.Group(); const cg = new THREE.ExtrudeGeometry(sh, { depth: L, bevelEnabled: false }); cg.translate(0, 0, -L / 2); coil.add(new THREE.Mesh(cg, cu));
  const tip = h.r_tip, wid = Math.max(...inner.map(q => q[0])) * .8, rIn = inner[0][1] + s * .8, core = new THREE.Shape(), ci = off(gap + th + .5).filter(q => q[0] > .3); if (ci.length > 2) { const CV = [...ci.map(q => [-q[0], q[1]]).reverse(), ...ci]; CV.forEach((q, i) => i ? core.lineTo(q[0], q[1]) : core.moveTo(q[0], q[1])); const k = new THREE.ExtrudeGeometry(core, { depth: L * .8, bevelEnabled: false }); k.translate(0, 0, -L * .4); coil.add(new THREE.Mesh(k, dark)); }
  const m = h.ring.module, arm = 60 + 3 * m, lean = arm * .9, back = tip + s * 1.6 * m, yb = r => back + s * r; const tube = (x0) => { const c = new THREE.CatmullRomCurve3([new THREE.Vector3(x0, outer[outer.length - 1][1], 0), new THREE.Vector3(x0, yb(0), 0), new THREE.Vector3(x0 - lean * .35, yb(arm * .4), 0), new THREE.Vector3(x0 - lean, yb(arm), 0)]); return new THREE.Mesh(new THREE.TubeGeometry(c, 40, Math.min(2.6, m * .2), 14), cu); };
  coil.add(tube(-wid), tube(wid)); const body = new THREE.Mesh(new THREE.BoxGeometry(46, 60, 62), dark); body.position.set(-lean, yb(arm + 30), 0); coil.add(body); const plate = new THREE.Mesh(new THREE.BoxGeometry(50, 6, 66), st); plate.position.set(-lean, yb(arm + 2), 0); coil.add(plate);
  // spray head follows the coil
  const q0 = P.quench_distance ?? 15, qL = P.quench_length || 40, hh = Math.min(Math.max(qL, 12), 70); head = new THREE.Group(); const box = new THREE.Mesh(new THREE.BoxGeometry(Math.max(6, m * .62), 9, hh), st); box.position.set(0, tip + s * (.6 * m + 7), -L / 2 - q0 - qL / 2); head.add(box);
  { const zc = -L / 2 - q0 - qL / 2, c = new THREE.CatmullRomCurve3([new THREE.Vector3(0, tip + s * (.6 * m + 13), zc), new THREE.Vector3(-lean * .3, tip + s * (.6 * m + arm * .5), zc), new THREE.Vector3(-lean, yb(arm), -20)]); head.add(new THREE.Mesh(new THREE.TubeGeometry(c, 30, 4, 14), dark)); } coil.add(head);
  const lg = new THREE.InstancedBufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0], 3)); const A = new Float32Array(sprayN * 3), E = new Float32Array(sprayN * 3), H = new Float32Array(sprayN);
  let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let i = 0; i < sprayN; i++) { const q = prof[Math.floor(rnd() * n)], sg = rnd() < .5 ? -1 : 1, z = rnd(); A.set([(rnd() - .5) * m * .8, tip + s * .6 * m, z], 3 * i); E.set([sg * q[0], q[1], Math.min(1, Math.max(0, z + (rnd() - .5) * .16))], 3 * i); H[i] = rnd(); }
  lg.setAttribute('a', new THREE.InstancedBufferAttribute(A, 3)); lg.setAttribute('e', new THREE.InstancedBufferAttribute(E, 3)); lg.setAttribute('h', new THREE.InstancedBufferAttribute(H, 1)); lg.instanceCount = sprayN;
  spray = new THREE.LineSegments(lg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, z0: { value: 0 }, z1: { value: 0 }, lim: { value: new THREE.Vector2(...h.gear_zone) } }, vertexShader: `attribute vec3 a, e; attribute float h; uniform float t, z0, z1; uniform vec2 lim; varying float f; void main(){ float u = fract(t * 1.7 + h); float x = clamp(u + position.x * .22 - .11, 0., 1.); vec3 p = mix(a, e, x); p.z = mix(z0, z1, p.z); f = (z1 - z0 < 1. || p.z < lim.x || p.z > lim.y) ? 0. : .75 * (1. - .4 * u); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.); }`, fragmentShader: `varying float f; void main(){ if (f < .01) discard; gl_FragColor = vec4(.42, .66, .95, f); }` }));
  spray.frustumCulled = false; toolG.add(coil, spray);
  // table under the start face
  const ri = inn ? h.r_root + 78 : h.ring.DL / 2, ro = inn ? h.ring.DL / 2 : h.ring.gear_location === 'De' ? h.r_root - 100 : h.ring.gear_location === 'A' ? h.r_root - 100 : h.ring.De / 2, t = new THREE.Mesh(new THREE.LatheGeometry([[ri - 70, -46], [ro + 90, -46], [ro + 90, -26], [ro + 86, -22], [ri - 66, -22], [ri - 70, -26], [ri - 70, -46]].map(q => new THREE.Vector2(Math.max(q[0], 20), q[1])), 160), new THREE.MeshStandardMaterial({ color: 0x2c333b, metalness: .5, roughness: .65 })); t.rotation.x = Math.PI / 2; bench.add(t);
  const face = inn ? [h.r_root, h.ring.DL / 2] : [h.ring.DL / 2, h.ring.gear_location === 'De' ? h.r_root : h.ring.De / 2], rm = face[0] + (face[1] - face[0]) * .62; for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 + .2, b = new THREE.Mesh(new THREE.BoxGeometry(34, Math.max((face[1] - face[0]) * .55, 14), 21.5), st); b.position.set(rm * Math.sin(a), rm * Math.cos(a), -11); b.rotation.z = -a; bench.add(b); }
  // bolt holes are marks on the flange faces, not part of the mesh
  const nH = args.holes?.[0] || 0, dH = args.holes?.[1] || 14; if (nH && !(h.ring.gear_location === 'C' && h.ring.Li / 2 < h.ring.Di / 2)) { const g = new THREE.CircleGeometry(dH / 2, 28), mm = new THREE.InstancedMesh(g, new THREE.MeshBasicMaterial({ color: 0x080a0d, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 }), nH * 2), M = new THREE.Matrix4(), rb = (inn ? h.ring.Li : h.ring.Le) / 2, zf = inn ? [h.height - h.ring.flange, h.height] : [0, h.ring.flange]; for (let i = 0; i < nH; i++) zf.forEach((z, k) => { const a = (i + .5) * 2 * Math.PI / nH; M.makeTranslation(rb * Math.sin(a), rb * Math.cos(a), z + (k ? .25 : -.25)); mm.setMatrixAt(2 * i + k, M); }); mm.name = 'holes'; deco.add(mm); }
  // the other ring, the balls: drawn from the sketch dimensions, not calculated
  const o = new THREE.Group(); o.name = 'other'; const q = h.ring, rb = Math.min(Math.abs(q.A - q.DL) * .28, 11), gl = new THREE.MeshPhysicalMaterial({ color: 0x9fb4c8, metalness: .1, roughness: .25, transparent: true, opacity: .22, side: THREE.DoubleSide, depthWrite: false }), dz = q.H - (inn ? q.Hi : q.He);
  const pts = inn ? [[q.DL / 2 + 1, -dz], [q.De / 2, -dz], [q.De / 2, -dz + q.flange], [q.A / 2, -dz + q.flange], [q.A / 2, -dz + q.He], [q.DL / 2 + 1, -dz + q.He], [q.DL / 2 + 1, -dz]] : [[q.DL / 2 - 1, dz], [q.C / 2, dz], [q.C / 2, q.H - q.flange], [q.Di / 2, q.H - q.flange], [q.Di / 2, q.H], [q.DL / 2 - 1, q.H], [q.DL / 2 - 1, dz]];
  const lt = new THREE.Mesh(new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], -p[1])), 200), gl); lt.rotation.x = -Math.PI / 2; o.add(lt); const nb = Math.floor(Math.PI * q.DL / (2.3 * rb)), bm = new THREE.InstancedMesh(new THREE.SphereGeometry(rb, 18, 14), st, nb), M = new THREE.Matrix4(), zb = (inn ? -dz + q.H / 2 : q.H / 2); for (let i = 0; i < nb; i++) { const a = i * 2 * Math.PI / nb; M.makeTranslation(q.DL / 2 * Math.sin(a), q.DL / 2 * Math.cos(a), zb); bm.setMatrixAt(i, M); } o.add(bm); deco.add(o);
}
const coilZ = t => { const T = D.head.timing, P = D.head.process, go = P.heat_up_time + P.start_dwell; return T.za + P.scan_speed * Math.min(Math.max(t - go, 0), (T.zb - T.za) / P.scan_speed); };
const frame = (ts, t) => { let i = 0; const n = ts.length; if (t >= ts[n - 1]) return n - 1.0001; while (i < n - 2 && ts[i + 1] < t) i++; return i + Math.min(Math.max((t - ts[i]) / (ts[i + 1] - ts[i]), 0), .9999); };
function moment() {                                               // place coil and spray at the time shown
  if (!D?.head.timing) return; const T = D.head.timing, P = D.head.process, t = S.t, hl = P.coil_length / 2, z = coilZ(t), pr = tab === 'process'; toolG.visible = pr; if (!pr) return;
  U.uFr1.value = frame(D.a.t1, t); U.uFr2.value = D.a.t2 ? frame(D.a.t2, t) : 0; toolG.rotation.z = -S.gap * D.alpha; const end = T.t_off + P.end_quench_delay, away = Math.min(Math.max((t - T.t_off) / 1.2, 0), 1), s = D.head.internal ? -1 : 1; coil.position.set(0, s * away * away * (3 - 2 * away) * D.head.ring.module * 3.2, z); coil.visible = S.machine; 
  const top = Math.min(z, T.zb) - hl - P.quench_distance, u = spray.material.uniforms; if (t >= end) { u.z0.value = D.head.gear_zone[0]; u.z1.value = D.head.gear_zone[1]; } else { u.z0.value = top - P.quench_length; u.z1.value = top; } spray.visible = S.machine && !(t > T.t_off && t < end);
  const go = P.heat_up_time + P.start_dwell, ph = t < P.heat_up_time ? 'Heating up' : t < go ? 'Holding at the start' : t < T.t_off - P.end_dwell ? 'Scanning' : t < T.t_off ? 'Holding at the end' : t < end ? 'Power off' : 'Final quench'; let a = -1e9; { const X = D.phaseNow || (() => 0); a = X(); }
  $('#phase').textContent = ph; $('#clock').textContent = `${t.toFixed(1)} s`; dirty = true;
}
function visible() {
  const pr = tab === 'process'; bench.visible = S.machine && (pr || D?.head.kind === 'geometry') && S.show === 'ring' && !S.flip; for (const o of deco.children) o.visible = o.name === 'holes' ? S.holes && S.show === 'ring' && !S.top && !S.bot && !S.wedge && !(tab !== 'process' && S.scale > 0 && D.a.cU) : S.other && S.show === 'ring';
  root.rotation.x = S.flip ? Math.PI / 2 : -Math.PI / 2; root.position.y = D ? (S.flip ? D.head.height / 2 : -D.head.height / 2) : 0; dirty = true;
}
// --- labels ------------------------------------------------------------------------------------------
const lab = $('#labels'); let dimObj = new THREE.Group(); root.add(dimObj);
function dims() {
  dimObj.clear(); lab.innerHTML = ''; if (!D || !S.dims || tab !== 'result' || !args.dims || S.show !== 'ring') return; const H = D.head.height, m = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: .85, depthTest: false });
  args.dims.forEach((d, i) => { const a = (-34 + 27 * i) * Math.PI / 180, r = d.dia / 2, z = d.z ?? H + 6, g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-r * Math.sin(a), -r * Math.cos(a), z), new THREE.Vector3(r * Math.sin(a), r * Math.cos(a), z)]), l = new THREE.Line(g, m); l.renderOrder = 9; dimObj.add(l);
    const e = document.createElement('div'); e.className = 'dim'; e.innerHTML = `<b>${d.key}</b> ${sg(d.value)} mm<small>${d.lo !== undefined ? sg(d.lo) + ' to ' + sg(d.hi) : ''}</small>`; const k = [.62, -.5, .1, -.15][i % 4]; e.p = new THREE.Vector3(r * Math.sin(a) * k, r * Math.cos(a) * k, z); lab.append(e); });
}
const sg = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(3);
let pin = null; const ray = new THREE.Raycaster();
function pick(ev) {
  if (!D || !ring) return; const b = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((ev.clientX - b.left) / b.width * 2 - 1, 1 - (ev.clientY - b.top) / b.height * 2), cam); root.updateMatrixWorld(true); for (const r of rings) r.boundingSphere = null; const h = ray.intersectObjects(rings)[0]; $('#tip')?.remove(); pin = null; if (!h) { dirty = true; return; }
  const inv = h.object.matrixWorld.clone().invert(), loc = h.point.clone().applyMatrix4(inv), p = h.object.userData.list[h.instanceId], M = new THREE.Matrix4().makeRotationZ(p * D.alpha), q = loc.clone().applyMatrix4(M), g = h.object.geometry; let bi = 0, bd = 1e9; for (const v of [h.face.a, h.face.b, h.face.c]) { const d = new THREE.Vector3().fromBufferAttribute(g.attributes.position, v).distanceTo(q); if (d < bd) { bd = d; bi = v; } }
  const nid = g.attributes.aNid.getX(bi), mir = g.attributes.aMir.getX(bi), k = h.instanceId, st = g.attributes.iSt.array.slice(4 * k, 4 * k + 4), P = new THREE.Vector3().fromBufferAttribute(g.attributes.position, bi), th = (Math.atan2(P.x, P.y) + p * D.alpha) * 180 / Math.PI, fin = st[3] > .5 ? mir : nid, now = st[2] > .5 ? mir : nid, rows = [['Radius', Math.hypot(P.x, P.y).toFixed(1) + ' mm'], ['Angle', ((th + 360) % 360).toFixed(1) + '°'], ['From upper face', P.z.toFixed(1) + ' mm']];
  const get = f => half(D.a['f_' + f][fin]); if (tab === 'process' && D.a.T1) { const T = st[1] === 1 ? ['T1', U.uFr1.value] : st[1] === 3 ? ['T2', U.uFr2.value] : null; let t = U.uAmb.value; if (T) { const a = Math.floor(T[1]), w = T[1] - a, X = D.a[T[0]]; t = half(X[a * D.n + now]) * (1 - w) + half(X[(a + 1) * D.n + now]) * w; } rows.push(['Temperature', t.toFixed(0) + ' °C']); }
  else if (D.a.f_HV && st[1] > 3.5) { if (D.a.cU) { const C = D.coef, Rn = D.a.cU.shape[1], v = [0, 0, 0]; for (let r = 0; r < Rn; r++) for (let c = 0; c < 3; c++) v[c] += C[p * Rn + r] * D.a.B[3 * (r * D.n + nid) + c]; if (D.a.temper && U.uTemperOn.value) for (let c = 0; c < 3; c++) v[c] += D.a.temper[3 * nid + c]; rows.push(['Radial shift', sg(v[0]) + ' mm'], ['Axial shift', sg(v[2]) + ' mm']); }
    const id = S.field; for (const f of new Set([id, 'HV', 'Tmax'])) if (FIELDS[f] && D.a['f_' + f]) rows.push([FIELDS[f][0], fmt(get(f)) + ' ' + FIELDS[f][1]]); }
  pin = document.createElement('div'); pin.id = 'tip'; pin.innerHTML = '<i></i><table>' + rows.map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('') + '</table>'; const w = P.applyMatrix4(new THREE.Matrix4().makeRotationZ(-p * D.alpha)); pin.p = w; $('#stage').append(pin); dirty = true;
}
const v3 = new THREE.Vector3(); const place = e => { v3.copy(e.p).applyMatrix4(root.matrixWorld).project(cam); e.style.transform = `translate(${(v3.x + 1) / 2 * canvas.clientWidth}px,${(1 - v3.y) / 2 * canvas.clientHeight}px)`; };

// --- camera ------------------------------------------------------------------------------------------
let fly = null;
function view(name, quick) {
  if (!D) return; const h = D.head, Ro = (h.internal ? h.ring.DL : Math.max(h.ring.De, h.ring.A)) / 2, fit = Ro / Math.sin(cam.fov * Math.PI / 360) * Math.max(1, 1.34 / cam.aspect), g = -around() * D.alpha; let to, at = new THREE.Vector3();
  if (S.show !== 'ring' && name !== 'gap') name = name === 'iso' ? 'gap' : name;
  const sgn = S.flip ? -1 : 1, dir = (a, r, y) => new THREE.Vector3(Math.sin(-g + a) * r, y, -Math.cos(-g + a) * r * sgn);
  const a = 0, rm = h.r_root; if (name === 'top') to = new THREE.Vector3(0, fit * 1.02, .01); else if (name === 'side') to = new THREE.Vector3(0, fit * .05, fit * .96); else if (name === 'gap') { const m = h.ring.module, s = h.internal ? -1 : 1, k = Math.max(m * 17, h.height * 3.6) / Math.min(1, cam.aspect), zm = (h.gear_zone[0] + h.gear_zone[1]) / 2 - h.height / 2, up = h.internal || h.ring.gear_location === 'A' ? (S.flip ? 1 : -1) * (h.internal ? 1 : -1) : 1;
    at = dir(0, (h.r_root + h.r_tip) / 2, zm * sgn); to = dir(0, rm + s * k * .8, zm * sgn + up * k * (up > 0 ? .5 : .13)); to.add(new THREE.Vector3(Math.cos(-g), 0, Math.sin(-g) * sgn).multiplyScalar(k * (tab === 'process' ? .16 : .5))); }
  else to = new THREE.Vector3(fit * .42, fit * .50, fit * .60);
  if (quick) { cam.position.copy(to); orbit.target.copy(at); orbit.update(); } else fly = { p0: cam.position.clone(), p1: to, a0: orbit.target.clone(), a1: at, k: 0 }; dirty = true;
}
function size() { const w = canvas.clientWidth, h = canvas.clientHeight, r = Math.min(devicePixelRatio || 1, 2); if (!w || !h) return; if (canvas.width !== Math.round(w * r) || canvas.height !== Math.round(h * r)) { R3.setPixelRatio(r); R3.setSize(w, h, false); composer.setPixelRatio(r); composer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true; } }
let last = 0, shotsWanted = 0;
function draw() { root.updateMatrixWorld(true); if (D?.real && U.uGlow.value) composer.render(); else R3.render(scene, cam); for (const e of lab.children) place(e); if (pin) place(pin); }
function tick(now) {
  requestAnimationFrame(tick); const dt = Math.min((now - last) / 1000, .1); last = now; if (document.hidden) return; size();
  if (fly) { fly.k = Math.min(1, fly.k + dt / .7); const e = 1 - (1 - fly.k) ** 3; cam.position.lerpVectors(fly.p0, fly.p1, e); orbit.target.lerpVectors(fly.a0, fly.a1, e); if (fly.k >= 1) fly = null; dirty = true; }
  if (S.spin && D) { const q = cam.position.clone().sub(orbit.target), a = dt * .25; q.applyAxisAngle(new THREE.Vector3(0, 1, 0), a); cam.position.copy(orbit.target).add(q); dirty = true; }
  if (S.play && D) step(dt); orbit.update(); if (spray?.visible && toolG.visible && S.play) { spray.material.uniforms.t.value += dt; dirty = true; }
  if (dirty) { dirty = false; draw(); }
}
function nextGap(d) { const z = D.z, rk = D.a.ranks; if (D.head.kind === 'heat') return 0; const k = rk ? rk[S.gap] : S.gap, n = k + d; if (n < 0 || n >= z) return null; return rk ? rk.indexOf(n) : n; }
function step(dt) {
  if (tab === 'process') { S.t += dt * S.speed; const T = D.head.timing.t_end; if (S.t > T) { const g = nextGap(1); if (g === null || D.head.kind === 'heat') { S.t = 0; if (g === null) S.play = false; } else { S.t = 0; setGap(g, true); } } sync(); moment(); }
  else if (tab === 'build') { S.acc = (S.acc || 0) + dt * 12; if (S.acc >= 1) { S.built = Math.min(D.z, S.built + Math.floor(S.acc)); S.acc = 0; if (S.built >= D.z) S.play = false; sync(); states(); paintBuild(); } }
}
function setGap(g, follow) { const old = S.gap; S.gap = g; if (S.show !== 'ring') build(); states(); moment(); if (follow && S.follow) { const a = -(g - old) * D.alpha * (S.flip ? -1 : 1), ax = new THREE.Vector3(0, 1, 0); cam.position.applyAxisAngle(ax, a); orbit.target.applyAxisAngle(ax, a); } sync(); }
function paintBuild() {
  const b = D.head.buildup; if (!b) return; const k = S.built, tip = D.head.ring.gear_location, names = ['DL', tip].filter(n => b[n]), z = D.z, all = names.flatMap(n => b[n]), lo = Math.min(0, ...all), hi = Math.max(0, ...all), X = i => 34 + 176 * i / z, Y = v => 8 + 64 * (hi - v) / (hi - lo || 1), col = ['#7fb2ff', '#ffb067'];
  $('#mini').innerHTML = `<svg viewBox="0 0 270 92" role="img" aria-label="Mean diameter change against hardened gaps"><line x1="34" x2="210" y1="${Y(0)}" y2="${Y(0)}" stroke="#ffffff44"/>${names.map((n, i) => `<polyline fill="none" stroke="${col[i]}" stroke-opacity=".3" stroke-width="2" points="${b[n].map((v, j) => X(j) + ',' + Y(v)).join(' ')}"/><polyline fill="none" stroke="${col[i]}" stroke-width="2" points="${b[n].slice(0, k + 1).map((v, j) => X(j) + ',' + Y(v)).join(' ')}"/><circle cx="${X(k)}" cy="${Y(b[n][k])}" r="4" fill="${col[i]}"/>`).join('')}<text x="34" y="88">0</text><text x="210" y="88" text-anchor="end">${z} gaps</text></svg><div>${names.map((n, i) => `<p><i style="background:${col[i]}"></i>${n} <b>${sg(b[n][k])} mm</b></p>`).join('')}</div>`;
}

// --- pictures and film ---------------------------------------------------------------------------------
function picture() {
  size(); draw(); const c = document.createElement('canvas'); c.width = canvas.width; c.height = canvas.height; const g = c.getContext('2d'), k = canvas.width / canvas.clientWidth, sans = '"Segoe UI",system-ui,sans-serif'; g.drawImage(canvas, 0, 0); g.scale(k, k); g.fillStyle = '#fff'; g.textBaseline = 'alphabetic'; g.font = `600 15px ${sans}`; g.fillText(args.title || '', 18, 30); g.font = `13px ${sans}`; g.fillStyle = '#ffd9a0'; g.fillText(args.label || '', 18, 50);
  if (cur.on) { const y = c.height / k - 262; g.drawImage($('#bar'), 18, y, 14, 220); g.fillStyle = '#fff'; g.font = `600 13px ${sans}`; g.fillText(`${cur.name} (${cur.unit})`, 18, y - 12); g.font = `12px ${sans}`; for (let i = 0; i <= 5; i++) g.fillText(fmt(cur.hi - (cur.hi - cur.lo) * i / 5), 40, y + 220 * i / 5 + 4); if (cur.iso > 0) g.fillText(`White line: ${cur.iso} HV`, 18, y + 242); }
  if (tab !== 'process' && S.scale > 0 && D.a.cU) { g.fillStyle = '#d5dbe2'; g.font = `12px ${sans}`; g.textAlign = 'right'; g.fillText(`Change of shape drawn ${S.scale} times larger`, c.width / k - 18, c.height / k - 18); g.textAlign = 'left'; }
  if (tab === 'process') { g.fillStyle = '#d5dbe2'; g.font = `12px ${sans}`; g.textAlign = 'right'; g.fillText(`Gap ${S.gap + 1}, ${$('#phase').textContent.toLowerCase()}, ${S.t.toFixed(1)} s`, c.width / k - 18, c.height / k - 18); g.textAlign = 'left'; }
  for (const e of lab.children) { const m = e.style.transform.match(/translate\(([-\d.]+)px, ?([-\d.]+)px\)/); if (!m) continue; const x = +m[1], y = +m[2], t = e.innerText.replace(/\n/g, '  '); g.font = `600 12px ${sans}`; const w = g.measureText(t).width; g.fillStyle = 'rgba(12,16,20,.82)'; g.fillRect(x - w / 2 - 7, y - 11, w + 14, 22); g.fillStyle = '#fff'; g.fillText(t, x - w / 2, y + 4); }
  return c;
}
const caption = () => tab === 'process' ? `${cur.on ? cur.name : 'Heating and spray'} at gap ${S.gap + 1}, ${S.t.toFixed(1)} s (${$('#phase').textContent.toLowerCase()})` : `${cur.on ? cur.name : 'Ring'}${D.a.cU && S.scale ? `, change of shape drawn ${S.scale} times larger` : ''}${tab === 'build' ? `, after ${S.built} gaps` : ''}`;
const save = (url, n) => { const a = document.createElement('a'); a.href = url; a.download = n; a.click(); };
let rec = null; function film() { if (rec) { rec.stop(); return; } const m = ['video/mp4;codecs=avc1.42E01E', 'video/webm;codecs=vp9', 'video/webm'].find(t => window.MediaRecorder && MediaRecorder.isTypeSupported(t)); if (!m) return say('This browser cannot record video.'); const ch = []; rec = new MediaRecorder(canvas.captureStream(30), { mimeType: m, videoBitsPerSecond: 14e6 }); rec.ondataavailable = e => ch.push(e.data); rec.onstop = () => { save(URL.createObjectURL(new Blob(ch, { type: m })), 'ring.' + (m.includes('mp4') ? 'mp4' : 'webm')); rec = null; $('#film').classList.remove('on'); $('#film span').textContent = 'Record video'; }; rec.start(); $('#film').classList.add('on'); $('#film span').textContent = 'Stop recording'; }
let sayT; const say = t => { const e = $('#say'); e.textContent = t; e.hidden = false; clearTimeout(sayT); sayT = setTimeout(() => e.hidden = true, 2600); };

// --- controls ------------------------------------------------------------------------------------------
function sync() {
  if (!D) return; const k = D.head.kind; $$('#tabs button').forEach(b => { b.setAttribute('aria-pressed', b.dataset.t === tab); b.hidden = k === 'geometry' || (b.dataset.t === 'build' && k !== 'ring'); }); $('#tabs').hidden = k === 'geometry';
  const pr = tab === 'process', bu = tab === 'build'; $('#time').hidden = !(pr || bu); $('#pInfo').hidden = !pr; $('#mini').hidden = !bu; $$('[data-for]').forEach(e => e.hidden = !e.dataset.for.split(' ').includes(k === 'geometry' ? 'geometry' : tab)); $('#scaleBox').hidden = !D.a.cU || pr;
  const s = $('#seek'); if (pr) { s.max = D.head.timing.t_end; s.step = .05; s.value = S.t; } if (bu) { s.max = D.z; s.step = 1; s.value = S.built; $('#clock').textContent = `${S.built} of ${D.z} gaps`; } $('#play').textContent = S.play ? 'Pause' : 'Play'; $('#gapNo').textContent = `Gap ${S.gap + 1} of ${D.z}`; $('#gapBox').hidden = !pr || k === 'heat'; $('#speedBox').hidden = !pr;
  $('#top').max = $('#bot').max = D.head.z.length - 2; $('#col').max = D.nc - 3; $('#colBox').hidden = S.show !== 'pitch'; $('#wedgeBox').hidden = S.show !== 'ring'; $('#wedge').max = D.z - 2; $('#wedgeV').textContent = S.wedge ? `${S.wedge} pitches` : 'closed'; $('#topV').textContent = fmt(D.head.z[S.top]) + ' mm'; $('#botV').textContent = fmt(D.head.z[D.head.z.length - 1 - S.bot]) + ' mm'; $('#scaleV').textContent = S.scale ? `${S.scale}×` : 'off';
  for (const [id, key] of TOG) $(id).checked = S[key]; $$('#show button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.show)); $$('#look button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.look)); $('#scale').value = S.scale; $('#speed').value = S.speed; $('#machine').closest('label').hidden = D.head.kind === 'geometry' && (S.flip || S.show !== 'ring'); $('#holes').closest('label').hidden = S.show !== 'ring' || (tab !== 'process' && S.scale > 0 && !!D.a.cU);
}
const TOG = [['#mesh', 'mesh'], ['#ghost', 'ghost'], ['#dims', 'dims'], ['#holes', 'holes'], ['#other', 'other'], ['#machine', 'machine'], ['#spin', 'spin'], ['#flip', 'flip'], ['#follow', 'follow'], ['#isoOn', 'iso']]; S.follow = true;
const flips = { result: true, build: true, process: false };
function setTab(t) { tab = t; S.flip = flips[t] && D.head.internal; S.play = t === 'process' && !shotsWanted; if (t === 'build' && !S.built) S.built = D.z; if (pin) { pin.remove(); pin = null; } if (S.show !== 'ring') build(); states(); paint(); moment(); toolG.visible = t === 'process'; visible(); dims(); if (t === 'build') paintBuild(); sync(); }
$$('#tabs button').forEach(b => b.onclick = () => { setTab(b.dataset.t); if (b.dataset.t === 'process') view('gap'); else view('iso'); });
$$('#views button').forEach(b => b.onclick = () => view(b.dataset.v)); $$('#show button').forEach(b => b.onclick = () => { if ((S.show === 'ring') !== (b.dataset.v === 'ring')) S.scale = b.dataset.v === 'ring' ? 150 : 25; S.show = b.dataset.v; build(); paint(); visible(); dims(); sync(); view(S.show === 'ring' ? 'iso' : 'gap'); });
$$('#look button').forEach(b => b.onclick = () => { S.look = b.dataset.v; paint(); sync(); });
const on = (id, f, ev = 'input') => $(id).addEventListener(ev, e => { f(e.target); sync(); });
on('#field', e => { S.field = e.value; S.lo = S.hi = null; $('#lo').value = $('#hi').value = ''; paint(); }, 'change'); on('#map', e => { S.map = e.value || null; paint(); }, 'change'); on('#bands', e => { S.bands = +e.value; paint(); }, 'change'); on('#lo', e => { S.lo = e.value === '' ? null : +e.value; paint(); }, 'change'); on('#hi', e => { S.hi = e.value === '' ? null : +e.value; paint(); }, 'change');
on('#scale', e => { S.scale = +e.value; paint(); visible(); sync(); }); let bt; const later = () => { clearTimeout(bt); bt = setTimeout(() => { build(); visible(); }, 60); }; on('#wedge', e => { S.wedge = +e.value; later(); }); on('#top', e => { S.top = Math.min(+e.value, D.head.z.length - 2 - S.bot); later(); }); on('#bot', e => { S.bot = Math.min(+e.value, D.head.z.length - 2 - S.top); later(); }); on('#col', e => { S.col = +e.value; later(); });
for (const [id, k] of TOG) on(id, e => { S[k] = e.checked; ringG.userData.mesh.visible = S.mesh; ringG.userData.ghost.visible = S.ghost; if (k === 'iso') paint(); visible(); moment(); dims(); if (k === 'flip') { flips[tab] = S.flip; view(S.show === 'ring' && tab !== 'process' ? 'iso' : 'gap'); } }, 'change');
on('#seek', e => { if (tab === 'process') { S.t = +e.value; moment(); } else { S.built = +e.value; states(); paintBuild(); } }); on('#speed', e => S.speed = +e.value, 'change'); $('#play').onclick = () => { S.play = !S.play; if (S.play && tab === 'build' && S.built >= D.z) S.built = 0; if (S.play && tab === 'process' && S.t >= D.head.timing.t_end - .1) S.t = 0; sync(); };
$('#prev').onclick = () => { const g = nextGap(-1); if (g !== null) setGap(g, true); }; $('#next').onclick = () => { const g = nextGap(1); if (g !== null) setGap(g, true); };
$('#png').onclick = () => { save(picture().toDataURL('image/png'), 'ring.png'); }; $('#film').onclick = film; $('#rep').onclick = () => { send({ id: Date.now(), png: picture().toDataURL('image/jpeg', .9), caption: caption() }); say('Picture added to the report'); };
$('#full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : $('#app').requestFullscreen().catch(() => say('Full screen is blocked here.'));
$('#hide').onclick = () => { const h = $('#panel').classList.toggle('closed'); $('#hide').textContent = h ? 'Show controls' : 'Hide controls'; };
let dn; canvas.addEventListener('pointerdown', e => dn = [e.clientX, e.clientY]); canvas.addEventListener('pointerup', e => { if (dn && Math.hypot(e.clientX - dn[0], e.clientY - dn[1]) < 4 && e.button === 0) pick(e); });
new ResizeObserver(() => { size(); dirty = true; }).observe(canvas);

// --- loading and the Streamlit connection -----------------------------------------------------------------
async function load(src) {
  $('#wait').hidden = false; try { const r = await fetch(src); if (!r.ok) throw new Error(r.status); show(unpack(await r.arrayBuffer())); } catch (e) { console.error(e); $('#wait').textContent = 'The 3D file could not be loaded.'; return; } $('#wait').hidden = true;
}
function show(q) {
  const same = D && D.head.internal === q.head.internal && Math.abs(D.head.r_root / q.head.r_root - 1) < .3 && D.head.kind === q.head.kind; for (const k of ['uBasis', 'uCoef', 'uF', 'uT1', 'uT2', 'uHv1', 'uOx', 'uTemper']) { U[k].value?.dispose(); U[k].value = blank(); }
  D = q; const a = D.a, h = D.head; D.n = a.p.length / 3; D.nc = h.info.nc; D.rowsCols = [h.info.nr, h.info.nc]; D.z = h.ring.teeth; D.alpha = 2 * Math.PI / D.z; D.rng = {}; D.fieldTex = null; U.uN.value = D.n; S.gap = 0; S.t = 0; S.built = 0; S.play = false; S.top = S.bot = S.col = S.wedge = 0; $('#top').value = $('#bot').value = $('#col').value = $('#wedge').value = 0; if (pin) { pin.remove(); pin = null; }
  if (a.cU) { D.coef = new Float32Array(D.z * a.cU.shape[1]); U.uBasis.value = vec3tex(a.B); U.uCoef.value = tex(D.coef, a.cU.shape[1], D.z, THREE.RedFormat, THREE.FloatType); if (a.temper) U.uTemper.value = vec3tex(a.temper); }
  if (a.T1) { U.uT1.value = scalar(a.T1); if (a.T2) U.uT2.value = scalar(a.T2); U.uHv1.value = scalar(a.hv1); U.uOx.value = scalar(a.f_Tmax); D.Tpeak = values('Tmax')[1]; U.uAmb.value = h.process.initial_temperature; U.uHv0.value = values('HV')[0]; }
  if (!a['f_' + S.field] && !(a.cU && /^d\d$/.test(S.field)) && S.field !== 'steel') S.field = 'HV'; tab = 'result'; S.flip = flips.result && h.internal; if (h.kind === 'heat') { S.show = 'five'; } else if (h.kind === 'geometry' || S.show === 'five') S.show = 'ring';
  const grp = {}; for (const [k, d] of Object.entries(FIELDS)) if (k === 'steel' || a['f_' + k] || (a.cU && /^d\d$/.test(k))) (grp[d[3]] ??= []).push(`<option value="${k}">${d[0]}</option>`); $('#field').innerHTML = Object.entries(grp).map(([g, o]) => `<optgroup label="${g}">${o.join('')}</optgroup>`).join(''); $('#field').value = S.field;
  machine(); build(); paint(); toolG.visible = false; visible(); dims(); sync(); size(); if (!same) view('iso', true); dirty = true;
}
const send = v => parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setComponentValue', value: v, dataType: 'json' }, '*');
window.addEventListener('message', e => { const m = e.data; if (!m || m.type !== 'streamlit:render') return; const a = m.args, old = args; args = a; document.documentElement.style.setProperty('--h', (a.height || 640) + 'px'); parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setFrameHeight', height: a.height || 640 }, '*'); $('#label').textContent = a.label || ''; $('#title').textContent = a.title || ''; $('#rep').hidden = !a.report; if (a.src !== token) { token = a.src; load(a.src); } else if (D && JSON.stringify(a.dims) !== JSON.stringify(old.dims)) dims(); });
$('#map').innerHTML = '<option value="">Automatic</option>' + MAPS.map(m => `<option value="${m}">${{ steel: 'Steel to yellow', thermal: 'Purple to yellow', heat: 'Heat', viridis: 'Violet to yellow', bluered: 'Blue to red', rainbow: 'Rainbow' }[m]}</option>`).join('');
requestAnimationFrame(tick); parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:componentReady', apiVersion: 1 }, '*');
window.__v = { S, U, view, setTab, show, sync, get D() { return D; }, moment, setGap, build, paint, visible, dims, states, draw, picture, cam, orbit, set args(a) { args = a; }, load };
