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
const S = { field: 'HV', map: null, bands: 0, lo: null, hi: null, scale: 150, show: 'ring', wedge: 0, sec: 'off', at: 0, wire: 'plain', sizes: true, plot: true, meas: false, ghost: false, dims: false, body: false, machine: true, spin: false, flip: false, look: 'glow', gap: 0, t: 0, play: false, speed: 5, built: 0, probe: false, iso: true };

// --- scene ------------------------------------------------------------------------------------------
if (!document.createElement('canvas').getContext('webgl2')) { $('#wait').textContent = 'The 3D view needs WebGL 2. Use a current Edge or Chrome and switch on hardware acceleration.'; }
const canvas = $('#c'), R3 = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, 5, 30000), orbit = new OrbitControls(cam, canvas);
orbit.enableDamping = true; orbit.dampingFactor = .12; orbit.addEventListener('change', () => dirty = true); orbit.zoomToCursor = true;
const pm = new THREE.PMREMGenerator(R3); scene.environment = pm.fromScene(new RoomEnvironment(), .03).texture; scene.environmentIntensity = .55;
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(900, 1500, 700); const rim = new THREE.DirectionalLight(0xa9c7ff, 1.1); rim.position.set(-1200, 500, -900); scene.add(key, rim);
const root = new THREE.Group(), ringG = new THREE.Group(), toolG = new THREE.Group(); scene.add(root); root.add(ringG, toolG);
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
const bodyMat = new THREE.MeshStandardMaterial({ color: 0x9aa7b5, metalness: .1, roughness: .7, transparent: true, opacity: .2, side: THREE.DoubleSide, depthWrite: false });
bodyMat.onBeforeCompile = s => { Object.assign(s.uniforms, U); s.vertexShader = s.vertexShader.replace('#include <common>', COMMON.replace(/precision[^;]+;\s*/g, '') + '\n#include <common>').replace('#include <begin_vertex>', 'vec3 transformed = position + fields(position);'); };
const lineMat = (col, a, sc) => new THREE.ShaderMaterial({ vertexShader: LINE_VS.replace('instanceMatrix4()', 'im').replace('void main(){', 'attribute mat4 im; void main(){'), fragmentShader: LINE_FS, uniforms: { ...U, ...(sc === undefined ? {} : { uScale: { value: sc } }), uCol: { value: new THREE.Color(col) }, uAlpha: { value: a } }, transparent: true, depthWrite: false });
const wireMat = new THREE.ShaderMaterial({ vertexShader: LINE_VS.replace('instanceMatrix4()', 'im').replace('void main(){', 'attribute mat4 im; void main(){'), fragmentShader: FRAG_HEAD.replace('varying float vVal', 'uniform float uAlpha; varying float vVal') + 'void main(){ vec3 c = uKind > 0 && vOk > 0.5 ? cmap(vVal) : vec3(0.52, 0.57, 0.63); if (uKind == 0) c = c * 0.7 + uGlow * glow(vTemp); gl_FragColor = vec4(c, uAlpha); }', uniforms: { ...U, uAlpha: { value: .62 } }, transparent: true, depthWrite: false });
const LM = { mesh: lineMat('#0b0f14', .34), feat: lineMat('#05080b', .8), ghost: lineMat('#ffffff', .55, 0), body: lineMat('#c9d4df', .28) };


// --- ring -------------------------------------------------------------------------------------------
let ring = null, rings = [], parts = [];
/** Gap in front. On a sector gear the middle of the arc, while no gap is being hardened. */
const around = () => tab === 'process' ? S.gap : D?.sector ? Math.floor(D.nP / 2) : 0;
// a ring closes, so pitch z - 1 meets pitch 0; a sector gear has nP pitches with an end piece (numbers -1 and nP) on each side
const before = p => D.sector ? p - 1 : (p - 1 + D.z) % D.z, after = p => D.sector ? p + 1 : (p + 1) % D.z, isEnd = p => D.sector && (p < 0 || p >= D.nP), row = p => isEnd(p) ? D.nP : p, turn = p => isEnd(p) ? 0 : p * D.alpha;
const cutting = () => S.sec === 'gap' || S.sec === 'tooth';        // lengthwise sections; the part before the plane is taken away
/** Pitch numbers drawn. Pitch p lies between gap p and gap p + 1. */
const shown = () => {
  const z = D.z, o = [], g = around();
  if (D.sector) { const all = [...(D.ends ? [-1] : []), ...Array(D.nP).keys(), ...(D.ends ? [D.nP] : [])], G = Math.min(g, D.nP - 1); return all.filter(p => S.show === 'pitch' ? p === G : (S.show !== 'five' || Math.abs(p - G) < 3) && (!cutting() || p >= G)); }
  if (S.show === 'pitch') return [g];
  if (S.show === 'five') return (cutting() ? [0, 1, 2] : [-2, -1, 0, 1, 2]).map(q => (q + g + z) % z);
  if (cutting()) { for (let p = 0; p < Math.ceil(z * .75); p++) o.push((p + g) % z); return o; }
  const w = S.wedge; for (let p = 0; p < z; p++) { const q = (p + Math.floor(w / 2) + z) % z; if (q >= w) o.push(p); } return o;
};
function build() {
  if (!D) return; ringG.clear(); const h = D.head, { cgear, clayer, cturn, cend } = D.a, list = shown(), has = new Set(list), attr = (x, k) => new THREE.Float32BufferAttribute(x, k), M = new THREE.Matrix4(); parts = []; rings = []; ringG.userData = { ghost: [] };
  const [g0] = h.info.gear_layers, lo = S.sec === 'across' ? g0 + S.at : -1, wire = S.wire === 'wire';
  const part = L => { const q = { list: L, st: new THREE.InstancedBufferAttribute(new Float32Array(4 * Math.max(L.length, 1)), 4), im: new Float32Array(16 * Math.max(L.length, 1)) }; L.forEach((p, i) => M.makeRotationZ(-turn(p)).toArray(q.im, 16 * i)); parts.push(q); return q; };
  const batch = (s, m, faces) => {                                  // surfaces and lines of one cut-out of the pitch
    const P3 = attr(s.pos, 3), N3 = attr(s.nr, 3), An = attr(s.nid, 1), Am = attr(s.mir, 1);
    return { mesh(idx, q) { if (!q.list.length || !idx.length) return; const g = new THREE.BufferGeometry(); g.setAttribute('position', P3); g.setAttribute('normal', N3); g.setAttribute('aNid', An); g.setAttribute('aMir', Am); g.setAttribute('iSt', q.st); g.setIndex(idx); const o = new THREE.InstancedMesh(g, m, q.list.length); o.instanceMatrix.array.set(q.im.subarray(0, 16 * q.list.length)); o.frustumCulled = false; o.userData.list = q.list; if (m === bodyMat) o.renderOrder = 3; else rings.push(o); ringG.add(o); },
      line(L, mt, q, vis = true) { if (!q.list.length) return; const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', attr(L.pos, 3)); g.setAttribute('aNid', attr(L.nid, 1)); g.setAttribute('aMir', attr(L.mir, 1)); g.setAttribute('iSt', q.st); g.setAttribute('im', new THREE.InstancedBufferAttribute(q.im, 16)); g.instanceCount = q.list.length; const o = new THREE.LineSegments(g, mt); o.frustumCulled = false; o.visible = vis; o.renderOrder = 2; ringG.add(o); return o; } };
  };
  // a section through the tooth halves the first pitch only, so that pitch gets a cut-out of its own
  const half1 = S.sec === 'tooth', main = list.filter(p => !isEnd(p)), sets = [...(half1 ? [[main.slice(0, 1), .5, 0], [main.slice(1), 0, 0]] : [[main, 0, 0]]), ...list.filter(isEnd).map(p => [[p], 0, p < 0 ? 1 : 2])];
  for (const [L, c1, ce] of sets) {
    const all = part(L), eL = part(L.filter(p => !c1 && !has.has(before(p)))), eR = part(L.filter(p => !has.has(after(p)))), mine = e => !cend || cend[e] === ce, keep = e => mine(e) && clayer[e] >= lo && cturn[e] >= c1;
    const s = skin(D, e => cgear[e] && keep(e), e => cgear[e] && mine(e)), B = batch(s, mat);
    if (!wire) B.mesh(s.idx, all); B.mesh(s.idxS, all); B.mesh(s.idxL, eL); B.mesh(s.idxR, eR);
    B.line(s.cutL, LM.feat, eL); B.line(s.cutR, LM.feat, eR); B.line(s.feat, wire ? wireMat : LM.feat, all); if (S.wire !== 'plain') B.line(s.mesh, wire ? wireMat : LM.mesh, all); ringG.userData.ghost.push(B.line(s.feat, LM.ghost, all, S.ghost));
    if (S.body) { const b = skin(D, e => !cgear[e] && keep(e)), C = batch(b, bodyMat); C.mesh(b.idx, all); C.mesh(b.idxL, eL); C.mesh(b.idxR, eR); C.line(b.feat, LM.body, all); }
  }
  ring = true; states(); $('#stat').textContent = `${(h.info.cells * D.nP + cgear.length - h.info.cells).toLocaleString('en')} hexahedral cells`; dirty = true;
}
/** State of every pitch: which of its two gaps came first and what has happened so far. */
function states() {
  if (!D || !ring) return; const z = D.z, one = D.head.kind === 'heat', geo = D.head.kind === 'geometry', pr = tab === 'process';
  for (const { list, st: { array: a } } of parts) list.forEach((p, i) => {
    if (isEnd(p)) { const g = p < 0 ? 0 : D.nP, rk = D.a.ranks, own = rk ? rk[g] : g, k = rk ? rk[S.gap] : S.gap; a.set([D.nP, geo ? 0 : !pr || k > own ? 4 : k === own ? 1 : 0, 0, 0], 4 * i); return; }     // lies beside one gap only
    const L = p, R = after(p), rk = D.a.ranks || null, rl = rk ? rk[L] : L, rr = rk ? rk[R] : R, first = Math.min(rl, rr), second = Math.max(rl, rr), now = pr ? S.gap : tab === 'build' ? S.built : D.nG; let st, cur = 0, fin = rr === second ? 1 : 0;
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
    const { B } = D.a, Rn = D.Rn, n = D.n, keepTab = tab; tab = 'result'; states(); tab = keepTab; const C = D.coef.slice(), c = +f[1], step = 1, n0 = D.sector ? D.head.info.nodes : n, P = [...Array(D.sector ? D.nP + (D.ends ? 1 : 0) : D.z).keys()].filter(p => p % Math.max(1, Math.floor(D.nP / 24)) === 0 || p === D.nP);
    for (const p of P) for (let i = p === D.nP ? n0 : 0; i < (p === D.nP ? n : n0); i += step) { let x = 0, y = 0, q = 0; for (let r = 0; r < Rn; r++) { const w = C[p * Rn + r], o = 3 * (r * n + i); x += w * B[o]; y += w * B[o + 1]; q += w * B[o + 2]; } if (D.a.temper) { x += D.a.temper[3 * i]; y += D.a.temper[3 * i + 1]; q += D.a.temper[3 * i + 2]; } const v = 1e3 * (c === 0 ? Math.hypot(x, y, q) : c === 1 ? x : c === 2 ? q : y); if (v < lo) lo = v; if (v > hi) hi = v; }
    states();
  } else for (const v of D.a['f_' + f]) { const x = half(v); if (x < -9e3) continue; if (x < lo) lo = x; if (x > hi) hi = x; }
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
  U.uScale.value = tab !== 'build' || !D.Rn ? 0 : S.scale; U.uR.value = tab !== 'process' ? D.Rn : 0; LM.ghost.uniforms.uScale.value = 0; const ink = real ? .38 : .75; LM.feat.uniforms.uAlpha.value = ink; legend(); dirty = true;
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
  toolG.clear(); const h = D.head, P = h.process || {}, inn = h.internal, s = inn ? -1 : 1;         // s: direction out of the gap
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
}
const coilZ = t => { const T = D.head.timing, P = D.head.process, go = P.heat_up_time + P.start_dwell; return T.za + P.scan_speed * Math.min(Math.max(t - go, 0), (T.zb - T.za) / P.scan_speed); };
const frame = (ts, t) => { let i = 0; const n = ts.length; if (t >= ts[n - 1]) return n - 1.0001; while (i < n - 2 && ts[i + 1] < t) i++; return i + Math.min(Math.max((t - ts[i]) / (ts[i + 1] - ts[i]), 0), .9999); };
function moment() {                                               // place coil and spray at the time shown
  if (!D?.head.timing) return; const T = D.head.timing, P = D.head.process, t = S.t, hl = P.coil_length / 2, z = coilZ(t), pr = tab === 'process'; toolG.visible = pr; if (!pr) return;
  U.uFr1.value = frame(D.a.t1, t); U.uFr2.value = D.a.t2 ? frame(D.a.t2, t) : 0; toolG.rotation.z = -S.gap * D.alpha; const end = T.t_off + P.end_quench_delay, away = Math.min(Math.max((t - T.t_off) / 1.2, 0), 1), s = D.head.internal ? -1 : 1; coil.position.set(0, s * away * away * (3 - 2 * away) * D.head.ring.module * 3.2, z); coil.visible = S.machine; 
  const top = Math.min(z, T.zb) - hl - P.quench_distance, u = spray.material.uniforms; if (t >= end) { u.z0.value = D.head.gear_zone[0]; u.z1.value = D.head.gear_zone[1]; } else { u.z0.value = top - P.quench_length; u.z1.value = top; } spray.visible = S.machine && !(t > T.t_off && t < end);
  const go = P.heat_up_time + P.start_dwell, ph = t < P.heat_up_time ? 'Heating up' : t < go ? 'Holding at the start' : t < T.t_off - P.end_dwell ? 'Scanning' : t < T.t_off ? 'Holding at the end' : t < end ? 'Power off' : 'Final quench'; let a = -1e9; { const X = D.phaseNow || (() => 0); a = X(); }
  $('#phase').textContent = ph; $('#clock').textContent = `${t.toFixed(1)} s`; coilAt(); dirty = true;
}
function visible() {
  root.rotation.x = S.flip ? Math.PI / 2 : -Math.PI / 2; root.position.y = D ? (S.flip ? D.mid : -D.mid) : 0; dirty = true;
}
// --- labels ------------------------------------------------------------------------------------------
const lab = $('#labels'); let dimObj = new THREE.Group(); root.add(dimObj);
function dims() {
  dimObj.clear(); lab.innerHTML = ''; sizes(); if (!D || !S.dims || tab !== 'build' || !args.dims || S.show !== 'ring') return; const H = D.head.height, m = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: .85, depthTest: false });
  args.dims.forEach((d, i) => { const a = (-34 + 27 * i) * Math.PI / 180, r = d.dia / 2, z = d.z ?? H + 6, g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-r * Math.sin(a), -r * Math.cos(a), z), new THREE.Vector3(r * Math.sin(a), r * Math.cos(a), z)]), l = new THREE.Line(g, m); l.renderOrder = 9; dimObj.add(l);
    const e = document.createElement('div'); e.className = 'dim'; e.innerHTML = `<b>${d.key}</b> ${sg(d.value)} mm<small>${d.lo !== undefined ? sg(d.lo) + ' to ' + sg(d.hi) : ''}</small>`; const k = [.62, -.5, .1, -.15][i % 4]; e.p = new THREE.Vector3(r * Math.sin(a) * k, r * Math.cos(a) * k, z); lab.append(e); });
}
// --- sizes, distances and the graph along the gear ------------------------------------------------------
/** Node lines along the scan in the plane through the tooth gap: root surface, flank at the reference circle, and the depth line of every layer. */
function alongLines() {
  if (D.lines) return D.lines; const { p, layer, side } = D.a, h = D.head, [g0, g1] = h.info.gear_layers, s = h.internal ? 1 : -1, z0 = h.gear_zone[0], prof = h.profile; let f = prof[0], b = 1e9;
  for (const q of prof) { const d = Math.abs(Math.hypot(q[0], q[1]) - h.r_pitch); if (d < b) { b = d; f = q; } }
  const L = []; for (let l = g0; l <= g1; l++) L.push({ z: h.z[l] - z0, col: [], flank: 0, d: 1e9 });
  for (let i = 0; i < D.n; i++) { const l = layer[i] - g0; if (l < 0 || l > g1 - g0) continue; const x = p[3 * i], y = p[3 * i + 1], q = L[l]; if (side[i] === 1) { const d = s * (Math.hypot(x, y) - h.r_root); if (d > -.05) q.col.push([Math.max(d, 0), i]); } const e = Math.hypot(x - f[0], y - f[1]); if (e < q.d) { q.d = e; q.flank = i; } }
  for (const q of L) q.col.sort((a, c) => a[0] - c[0]); return D.lines = L;
}
/** Value now shown at a node of pitch p, the same way the shader finds it. what: 'T' or a field. */
function valueAt(nid, what, st) {
  const m = D.a.mirror[nid]; if (what === 'T') { const now = st[2] > .5 ? m : nid, T = st[1] === 1 ? ['T1', U.uFr1.value] : st[1] === 3 ? ['T2', U.uFr2.value] : null; if (!T) return U.uAmb.value; const a = Math.floor(T[1]), w = T[1] - a, X = D.a[T[0]]; return half(X[a * D.n + now]) * (1 - w) + half(X[(a + 1) * D.n + now]) * w; }
  return half(D.a['f_' + what][st[3] > .5 ? m : nid]);
}
const stateOf = p => { const f = q => { for (const e of parts) { const i = e.list.indexOf(q); if (i >= 0) return e.st.array.slice(4 * i, 4 * i + 4); } }; const s = f(p); if (s) return s; const b = D.sector && f(p - 1); return b ? [b[0], b[1], 1 - b[2], 1 - b[3]] : [p, 4, 0, 0]; };      // the last gap of a sector gear is read from its other side
/** Hardened zone at the tooth root of the gap in front: where it starts and ends along the gear, and its depth halfway. */
function zone() {
  if (!D.a.f_HV || !args.limit) return null; const st = stateOf(around()); if (st[1] < 3.5) return null; const L = alongLines(), H = args.limit, v = L.map(q => valueAt(q.col[0][1], 'HV', st)), cross = (i, j) => L[i].z + (L[j].z - L[i].z) * (H - v[i]) / (v[j] - v[i]); let a = v.findIndex(x => x >= H); if (a < 0) return null; let b = v.length - 1; while (v[b] < H) b--;
  const m = L.reduce((q, r) => Math.abs(r.z - L.at(-1).z / 2) < Math.abs(q.z - L.at(-1).z / 2) ? r : q), c = m.col, V = c.map(q => valueAt(q[1], 'HV', st)); let k = V.findIndex(x => x < H), dep = 0; if (k > 0) dep = args.depth > 0 ? args.depth : c[k - 1][0] + (c[k][0] - c[k - 1][0]) * (H - V[k - 1]) / (V[k] - V[k - 1]);
  return { from: a ? cross(a - 1, a) : L[0].z, to: b < v.length - 1 ? cross(b, b + 1) : L.at(-1).z, dep, z: m.z };
}
let sizeObj = new THREE.Group(), coilTag = null, picks = []; root.add(sizeObj);
const sizeMat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: .9, depthTest: false }), hotMat = new THREE.LineBasicMaterial({ color: 0xffb067, transparent: true, opacity: .95, depthTest: false });
const cyl = (r, th, z) => new THREE.Vector3(r * Math.sin(th), r * Math.cos(th), z);
function tag(p, html, cls = '') { const e = document.createElement('div'); e.className = 'size ' + cls; e.innerHTML = `<span>${html}</span>`; e.p = p; lab.append(e); return e; }
function strokes(pts, m = sizeMat) { const l = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), m); l.renderOrder = 9; l.frustumCulled = false; sizeObj.add(l); }
/** Dimension line from a to b with end strokes along u and its text at the share k of the way. */
function measure(a, b, u, text, k = .5, m = sizeMat, cls = '') { const t = u.clone().multiplyScalar(Math.min(1.6, a.distanceTo(b) * .35 + .4)); strokes([a, b, a.clone().sub(t), a.clone().add(t), b.clone().sub(t), b.clone().add(t)], m); return tag(a.clone().lerp(b, k), text, cls); }
const mm = (v, d = 1) => (+v.toFixed(d)).toString() + ' mm';
function sizes() {
  sizeObj.clear(); lab.querySelectorAll('.size').forEach(e => e.remove()); coilTag = null; if (!D) return; const h = D.head, R = h.ring, [z0, z1] = h.gear_zone, s = h.internal ? 1 : -1, m = R.module, ez = new THREE.Vector3(0, 0, 1);
  if (picks.length) { picks.forEach(q => tag(q, '', 'dot')); if (picks.length === 2) { const [a, b] = picks, ra = Math.hypot(a.x, a.y), rb = Math.hypot(b.x, b.y); strokes([a, b], hotMat); tag(a.clone().lerp(b, .5), `<b>${a.distanceTo(b).toFixed(2)} mm</b><small>along the gear ${Math.abs(a.z - b.z).toFixed(2)}, radial ${Math.abs(ra - rb).toFixed(2)}</small>`, 'hot'); } }
  if (!S.sizes || tab === 'build') { dirty = true; return; }
  if (tab === 'process' && h.timing) { coilTag = tag(new THREE.Vector3(), '', 'hot'); coilAt(); }
  if (tab === 'process' && S.sec === 'off') { dirty = true; return; }
  if (S.show === 'ring' && S.sec === 'off' && D.sector) {
    const e = h.sector.end, a0 = -e, a1 = D.nP * D.alpha + e, zt = S.flip ? z0 - 3 : z1 + 3, big = Math.max(h.r_tip, h.sector.back), open = Math.min(a1 - a0, Math.PI), am = (a0 + a1) / 2, off = m * 1.6;
    if (a1 - a0 < Math.PI) { const A = cyl(big, a0, zt), B = cyl(big, a1, zt), u = cyl(1, am, 0); measure(A, B, u.clone().multiplyScalar(6), `End to end ${mm(2 * big * Math.sin(open / 2))}`, .5); }
    const t = a0 - off / h.r_root; measure(cyl(h.r_root, t, zt), cyl(h.sector.back, t, zt), cyl(1, t + Math.PI / 2, 0), `Rim ${mm(Math.abs(h.sector.back - h.r_root))}`); measure(cyl(h.r_root, t, zt), cyl(h.r_tip, t, zt), cyl(1, t + Math.PI / 2, 0), `Tooth ${mm(Math.abs(h.r_tip - h.r_root))}`);
    const ro = h.sector.back + s * 8; measure(cyl(ro, am, z0), cyl(ro, am, z1), cyl(6, am, 0), `Face width ${mm(z1 - z0)}`); tag(cyl((h.r_root + h.sector.back) / 2, am + .22 * (a1 - a0), zt), `${D.nP} teeth, ${((a1 - a0) * 180 / Math.PI).toFixed(1)}°`); dirty = true; return;
  }
  if (S.show === 'ring' && S.sec === 'off') {
    const zt = S.flip ? z0 - 3 : z1 + 3 + (h.height - z1 > 1 ? h.height - z1 : 0), dia = (r, a, t, k) => { const u = cyl(1, a + Math.PI / 2, 0); measure(cyl(-r, a, zt), cyl(r, a, zt), u.multiplyScalar(6), t, k); };
    dia(h.r_tip, -.45, `Tooth tips ⌀ ${mm(2 * h.r_tip)}`, .36); dia(h.r_root, .1, `Tooth root ⌀ ${mm(2 * h.r_root)}`, .62); const ro = (h.internal ? h.r_root + D.band : h.r_tip) + 14; measure(cyl(ro, .5, z0), cyl(ro, .5, z1), cyl(6, .5, 0), `Face width ${mm(z1 - z0)}`); dirty = true; return;
  }
  const th = (around() + (S.sec === 'tooth' ? .5 : 0)) * D.alpha, er = cyl(1, th, 0), et = cyl(1, th + Math.PI / 2, 0), back = h.r_root + s * D.band, w = m * .28, zc = S.sec === 'across' ? h.z[h.info.gear_layers[0] + S.at] : z0, near = cutting() && !S.flip ? z1 + w * 1.4 : zc - w * 1.4;
  // ruler along the gear, behind the band shown: 0 at the scan start
  if (cutting()) { const r = back + s * w, L = z1 - z0, step = L > 120 ? 20 : L > 45 ? 10 : L > 18 ? 5 : 2, P = [cyl(r, th, zc), cyl(r, th, z1)]; for (let q = 0; q <= L + 1e-6; q += step / 5) { if (z0 + q < zc - 1e-6) continue; const big = Math.abs(q / step - Math.round(q / step)) < 1e-6; P.push(cyl(r, th, z0 + q), cyl(r + s * w * (big ? 1 : .5), th, z0 + q)); if (big) tag(cyl(r + s * w * 2, th, z0 + q), `${Math.round(q)}`, 'tick'); } strokes(P); measure(cyl(r + s * w * 6.6, th, z0), cyl(r + s * w * 6.6, th, z1), er, `Face width ${mm(z1 - z0)}`); }
  if (S.sec === 'off') { const a = th + D.alpha * (S.show === 'pitch' ? .5 : D.sector && around() < 2 ? 1.5 : -1.5), r = h.r_tip - s * w * 1.4; measure(cyl(r, a, z0), cyl(r, a, z1), cyl(1, a, 0), `Face width ${mm(z1 - z0)}`); }
  if (S.sec !== 'gap' || S.show !== 'pitch') { const a = th + (S.sec === 'tooth' ? 0 : D.alpha * (S.sec === 'gap' || S.show === 'pitch' || D.sector && !around() ? .5 : -.5)); measure(cyl(h.r_tip, a, near), cyl(h.r_root, a, near), cyl(1, a + Math.PI / 2, 0), `Tooth height ${mm(Math.abs(h.r_root - h.r_tip))}`); }
  if (S.sec === 'off' || S.sec === 'across') { const a0 = (D.sector ? Math.min(around(), D.nP - 2) : around()) * D.alpha + .5 * D.alpha, P = [], n = 12, z = near - w; for (let i = 0; i < n; i++) P.push(cyl(h.r_pitch, a0 + D.alpha * i / n, z), cyl(h.r_pitch, a0 + D.alpha * (i + 1) / n, z)); for (const a of [a0, a0 + D.alpha]) P.push(cyl(h.r_pitch - w, a, z), cyl(h.r_pitch + w, a, z)); strokes(P); tag(cyl(h.r_pitch, a0 + D.alpha * .5, z), `Pitch ${mm(Math.PI * m, 2)}`); }
  const Z = tab === 'result' && S.sec !== 'across' ? zone() : null;
  if (Z && S.sec !== 'tooth') { const r = h.r_root - s * w * 1.5, c = q => cyl(r, th, z0 + q), L = z1 - z0; measure(c(Z.from), c(Z.to), er, `<b>Hardened ${mm(Z.to - Z.from, 0)}</b><small>at the root, ${args.limit} HV</small>`, .3, hotMat, 'hot'); if (Z.from > .3) measure(c(0), c(Z.from), er, `Soft ${mm(Z.from, 0)}`); if (L - Z.to > .3) measure(c(Z.to), c(L), er, `Soft ${mm(L - Z.to, 0)}`); if (Z.dep > 0 && S.sec === 'gap') measure(cyl(h.r_root, th, z0 + Z.z), cyl(h.r_root + s * Z.dep, th, z0 + Z.z), ez, `<b>Depth ${mm(Z.dep, 2)}</b>`, 1, hotMat, 'hot side'); }
  dirty = true;
}
function coilAt() { if (!coilTag) return; const h = D.head, z = coilZ(S.t), s = h.internal ? 1 : -1, th = S.gap * D.alpha, on = S.t < h.timing.t_off; coilTag.hidden = !on; coilTag.p.copy(cyl(h.r_tip - s * h.ring.module * 1.2, th, z)); coilTag.innerHTML = `<span><b>Coil ${(z - h.gear_zone[0]).toFixed(1)} mm</b><small>from the scan start</small></span>`; }
/** Graph of the shown quantity along the gear, from the scan start to the scan end, in the gap in front. */
function graph() {
  const c = $('#plot'), pr = tab === 'process', f = pr ? (S.look === 'hard' ? null : 'T') : S.field, ok = D && S.plot && S.sec === 'gap' && tab !== 'build' && (f === 'T' ? D.a.T1 : D.a['f_' + f]); $('#plotBox').hidden = !ok; if (!ok) return;
  const L = alongLines(), st = stateOf(around()), W0 = 400, H0 = 190, k = 2, g = c.getContext('2d'); if (c.width !== W0 * k) { c.width = W0 * k; c.height = H0 * k; } g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W0, H0);
  const F = FIELDS[f], unit = f === 'T' ? '°C' : F[1], dn = L[0].col.reduce((q, r) => Math.abs(r[0] - 2) < Math.abs(q[0] - 2) ? r : q)[0], N = [['Root surface', '#ffb067', q => valueAt(q.col[0][1], f, st)], [`${dn.toFixed(1)} mm below the root`, '#7fb2ff', q => valueAt(q.col.reduce((a, b) => Math.abs(b[0] - dn) < Math.abs(a[0] - dn) ? b : a)[1], f, st)], ['Flank surface', '#e8edf2', q => valueAt(q.flank, f, st)]].map(n => [n[0], n[1], L.map(n[2])]);
  let lo, hi, dv = 0; if (f === 'T') { lo = 0; hi = Math.ceil(D.Tpeak / 200) * 200; } else { const a = N.flatMap(n => n[2]); lo = Math.min(...a); hi = Math.max(...a); if (f === 'HV') { lo = Math.min(lo, 200); hi = Math.max(hi, 800); } const st2 = [1, 2, 2.5, 5, 10].map(q => q * 10 ** Math.floor(Math.log10((hi - lo) / 4 || 1))).find(q => q * 4 >= hi - lo) || 1; lo = Math.floor(lo / st2) * st2; hi = Math.ceil(hi / st2) * st2; if (hi <= lo) hi = lo + 1; dv = st2; }
  const X0 = 46, X1 = W0 - 12, Y0 = 44, Y1 = H0 - 34, len = L.at(-1).z, X = z => X0 + (X1 - X0) * z / len, Y = v => Y1 - (Y1 - Y0) * (v - lo) / (hi - lo), sans = '"Segoe UI",system-ui,sans-serif'; g.font = `11px ${sans}`; g.textBaseline = 'middle';
  if (pr) { const z = coilZ(S.t) - D.head.gear_zone[0], hl = D.head.process.coil_length / 2; if (S.t < D.head.timing.t_off) { const a = Math.max(X(z - hl), X0), b = Math.min(X(z + hl), X1); g.fillStyle = 'rgba(200,116,74,.32)'; g.fillRect(a, Y0, b - a, Y1 - Y0); g.fillStyle = '#e9b697'; g.textAlign = 'center'; g.fillText('coil', Math.min(Math.max(X(z), X0 + 12), X1 - 12), Y0 + 8); } }
  g.strokeStyle = 'rgba(255,255,255,.13)'; g.fillStyle = '#a9b4c0'; g.textAlign = 'right'; g.lineWidth = 1; dv ||= (hi - lo) / 4; for (let v = lo; v <= hi + dv / 9; v += dv) { const y = Y(v); g.beginPath(); g.moveTo(X0, y); g.lineTo(X1, y); g.stroke(); g.fillText(fmt(v).replace(/\.0+$/, ''), X0 - 6, y); }
  g.textAlign = 'center'; const sp = len > 120 ? 20 : len > 45 ? 10 : len > 18 ? 5 : 2; for (let q = 0; q <= len + 1e-6; q += sp) { g.beginPath(); g.moveTo(X(q), Y1); g.lineTo(X(q), Y1 + 4); g.stroke(); g.fillText(q, X(q), Y1 + 12); } g.fillText('Distance from the scan start (mm)', (X0 + X1) / 2, H0 - 8);
  if (f === 'HV' && args.limit) { g.setLineDash([4, 4]); g.strokeStyle = '#fff'; g.beginPath(); g.moveTo(X0, Y(args.limit)); g.lineTo(X1, Y(args.limit)); g.stroke(); g.setLineDash([]); }
  g.lineWidth = 2; for (const [, col, v] of N) { g.strokeStyle = col; g.beginPath(); v.forEach((y, i) => i ? g.lineTo(X(L[i].z), Y(y)) : g.moveTo(X(L[i].z), Y(y))); g.stroke(); }
  g.textAlign = 'left'; g.fillStyle = '#fff'; g.font = `600 12px ${sans}`; g.fillText(`${f === 'T' ? 'Temperature' : F[0]} along the gear${unit ? ` (${unit})` : ''}`, 10, 12); g.font = `11px ${sans}`; let x = 10; for (const [n, col] of N) { g.fillStyle = col; g.fillRect(x, 27, 12, 3); g.fillStyle = '#d5dbe2'; g.fillText(n, x + 17, 29); x += 30 + g.measureText(n).width; }
}
const sg = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(3);
let pin = null; const ray = new THREE.Raycaster();
function pick(ev) {
  if (!D || !ring) return; const b = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((ev.clientX - b.left) / b.width * 2 - 1, 1 - (ev.clientY - b.top) / b.height * 2), cam); root.updateMatrixWorld(true); for (const r of rings) r.boundingSphere = null; const h = ray.intersectObjects(rings)[0]; if (S.meas) { if (h) { if (picks.length > 1) picks = []; picks.push(root.worldToLocal(h.point.clone())); sizes(); } return; } $('#tip')?.remove(); pin = null; if (!h) { dirty = true; return; }
  const inv = h.object.matrixWorld.clone().invert(), loc = h.point.clone().applyMatrix4(inv), p = h.object.userData.list[h.instanceId], M = new THREE.Matrix4().makeRotationZ(turn(p)), q = loc.clone().applyMatrix4(M), g = h.object.geometry; let bi = 0, bd = 1e9; for (const v of [h.face.a, h.face.b, h.face.c]) { const d = new THREE.Vector3().fromBufferAttribute(g.attributes.position, v).distanceTo(q); if (d < bd) { bd = d; bi = v; } }
  const nid = g.attributes.aNid.getX(bi), mir = g.attributes.aMir.getX(bi), k = h.instanceId, st = g.attributes.iSt.array.slice(4 * k, 4 * k + 4), P = new THREE.Vector3().fromBufferAttribute(g.attributes.position, bi), th = (Math.atan2(P.x, P.y) + turn(p) - D.off) * 180 / Math.PI, fin = st[3] > .5 ? mir : nid, now = st[2] > .5 ? mir : nid, rows = [['Radius', Math.hypot(P.x, P.y).toFixed(1) + ' mm'], ['Angle', (D.sector ? th : (th + 360) % 360).toFixed(1) + '°' + (D.sector ? ' from the middle' : '')], ['From the scan start', (P.z - D.head.gear_zone[0]).toFixed(1) + ' mm']];
  const get = f => half(D.a['f_' + f][fin]); if (tab === 'process' && D.a.T1) { const T = st[1] === 1 ? ['T1', U.uFr1.value] : st[1] === 3 ? ['T2', U.uFr2.value] : null; let t = U.uAmb.value; if (T) { const a = Math.floor(T[1]), w = T[1] - a, X = D.a[T[0]]; t = half(X[a * D.n + now]) * (1 - w) + half(X[(a + 1) * D.n + now]) * w; } rows.push(['Temperature', t.toFixed(0) + ' °C']); }
  else if (D.a.f_HV && st[1] > 3.5) { if (D.Rn) { const C = D.coef, Rn = D.Rn, v = [0, 0, 0]; for (let r = 0; r < Rn; r++) for (let c = 0; c < 3; c++) v[c] += C[row(p) * Rn + r] * D.a.B[3 * (r * D.n + nid) + c]; if (D.a.temper && U.uTemperOn.value) for (let c = 0; c < 3; c++) v[c] += D.a.temper[3 * nid + c]; rows.push(['Radial shift', sg(v[0]) + ' mm'], ['Axial shift', sg(v[2]) + ' mm']); }
    const id = S.field; for (const f of new Set([id, 'HV', 'Tmax'])) if (FIELDS[f] && D.a['f_' + f] && get(f) > -9e3) rows.push([FIELDS[f][0], fmt(get(f)) + ' ' + FIELDS[f][1]]); }
  pin = document.createElement('div'); pin.id = 'tip'; pin.innerHTML = '<i></i><table>' + rows.map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('') + '</table>'; const w = P.applyMatrix4(new THREE.Matrix4().makeRotationZ(-turn(p))); pin.p = w; $('#stage').append(pin); dirty = true;
}
const v3 = new THREE.Vector3(); const place = e => { v3.copy(e.p).applyMatrix4(root.matrixWorld).project(cam); e.x = (v3.x + 1) / 2 * canvas.clientWidth; e.y = (1 - v3.y) / 2 * canvas.clientHeight; e.style.transform = `translate(${e.x}px,${e.y}px)`; };
/** Move plain size labels down until none covers another. */
function spread() {
  const done = []; for (const e of lab.children) { if (e.className.trim() !== 'size' || e.hidden) continue; e.w ||= e.firstChild.offsetWidth; let y = e.y; for (let k = 0; k < 6; k++) { const o = done.find(q => Math.abs(q.x - e.x) < (q.w + e.w) / 2 + 3 && Math.abs(q.at - y) < 22); if (!o) break; y = o.at + 23; } e.at = y; if (y !== e.y) e.style.transform = `translate(${e.x}px,${y}px)`; done.push(e); }
}

// --- camera ------------------------------------------------------------------------------------------
let fly = null;
function view(name, quick) {
  if (!D) return; const h = D.head, Ro = S.body ? (h.internal ? h.ring.DL / 2 : Math.max(h.r_tip, h.kind && h.ring.gear_location === 'A' ? h.ring.De / 2 : 0)) : h.internal ? h.r_root + D.band : h.r_tip, fit = Ro / Math.sin(cam.fov * Math.PI / 360) * Math.max(1, 1.34 / cam.aspect), g = D.off - around() * D.alpha; let to, at = new THREE.Vector3();
  if (S.sec !== 'off' && name === 'iso') name = 'sec'; if (name === 'sec') {
    root.updateMatrixWorld(true); const s = h.internal ? 1 : -1, [z0, z1] = h.gear_zone, t = (around() + (S.sec === 'tooth' ? .5 : 0)) * D.alpha, L = z1 - z0, span = Math.abs(h.r_root - h.r_tip) + D.band, rc = (h.r_tip + h.r_root + s * D.band) / 2, tan = Math.tan(cam.fov * Math.PI / 360), up = S.flip ? -1 : 1; let c, d, k;
    if (S.sec === 'across') { const z = h.z[h.info.gear_layers[0] + S.at]; k = Math.max(span * 1.9, D.alpha * rc * 3.2 / cam.aspect) / 2 / tan; c = cyl(rc, t, z); d = new THREE.Vector3(0, 0, -1).add(cyl(-s * .45, t, 0)).add(cyl(.12, t - Math.PI / 2, 0)); }
    else { const g = S.sec === 'gap' && S.plot && D.a.f_HV, low = g ? (tab === 'process' ? .34 : .17) : .04; k = Math.max(L * (g ? tab === 'process' ? 2.5 : 2.15 : 1.6), span * 2.9 / cam.aspect) / 2 / tan; c = cyl(rc, t, (z0 + z1) / 2 - up * L * low); d = cyl(1, t - Math.PI / 2, 0).add(cyl(-s * .34, t, 0)).add(new THREE.Vector3(0, 0, up * .24)); }
    at = root.localToWorld(c.clone()); to = root.localToWorld(c.add(d.normalize().multiplyScalar(k)));
  } else if (S.show !== 'ring' && name !== 'gap') name = name === 'iso' ? 'gap' : name;
  const sgn = S.flip ? -1 : 1, dir = (a, r, y) => new THREE.Vector3(Math.sin(-g + a) * r, y, -Math.cos(-g + a) * r * sgn);
  const a = 0, rm = h.r_root; if (name === 'sec') ; else if (name === 'top') to = new THREE.Vector3(0, fit * 1.02, .01); else if (name === 'side') to = new THREE.Vector3(0, fit * .05, fit * .96); else if (name === 'gap') { const m = h.ring.module, s = h.internal ? -1 : 1, k = Math.max(m * 17, (h.gear_zone[1] - h.gear_zone[0]) * 4.2) / Math.min(1, cam.aspect), zm = 0, up = h.internal || h.ring.gear_location === 'A' ? (S.flip ? 1 : -1) * (h.internal ? 1 : -1) : 1;
    at = dir(0, (h.r_root + h.r_tip) / 2, zm * sgn); to = dir(0, rm + s * k * .8, zm * sgn + up * k * (up > 0 ? .5 : .13)); to.add(new THREE.Vector3(Math.cos(-g), 0, Math.sin(-g) * sgn).multiplyScalar(k * (tab === 'process' ? .16 : .5))); if (tab === 'result') { const q = to.clone().sub(at); to.copy(at).add(q.multiplyScalar(1.18)); }; }
  else to = new THREE.Vector3(fit * .42, fit * .50, fit * .60); if (tab === 'build' && S.show === 'ring') { at.y -= fit * .09; to.y -= fit * .09; to.multiplyScalar(1.06); }
  if (D.sector && ['iso', 'top', 'side'].includes(name)) {         // an arc: look at its middle, from the side of the teeth
    const w = D.nP * D.alpha / 2 + h.sector.end, r1 = Math.max(h.r_tip, h.sector.back), r0 = Math.min(h.r_tip, h.sector.back) * Math.cos(Math.min(w, Math.PI)), half = Math.max(r1 * Math.sin(Math.min(w, Math.PI / 2)), (r1 - r0) / 2, h.height), k = half / Math.tan(cam.fov * Math.PI / 360) / Math.min(1.25, cam.aspect * .8) * 1.12, t = (h.internal ? 1 : -1) * sgn;
    at.set(0, 0, -(r1 + r0) / 2 * sgn); to = at.clone().add(name === 'top' ? new THREE.Vector3(0, k * 1.05, .01) : name === 'side' ? new THREE.Vector3(0, k * .06, k * t) : new THREE.Vector3(k * .3, k * .62, k * .72 * t));
  }
  if (quick) { cam.position.copy(to); orbit.target.copy(at); orbit.update(); } else fly = { p0: cam.position.clone(), p1: to, a0: orbit.target.clone(), a1: at, k: 0 }; dirty = true;
}
function size() { const w = canvas.clientWidth, h = canvas.clientHeight, r = Math.min(devicePixelRatio || 1, 2); if (!w || !h) return; if (canvas.width !== Math.round(w * r) || canvas.height !== Math.round(h * r)) { R3.setPixelRatio(r); R3.setSize(w, h, false); composer.setPixelRatio(r); composer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true; } }
let last = 0, shotsWanted = 0;
function draw() { root.updateMatrixWorld(true); if (D?.real && U.uGlow.value) composer.render(); else R3.render(scene, cam); for (const e of lab.children) place(e); spread(); if (pin) place(pin); }
function tick(now) {
  requestAnimationFrame(tick); const dt = Math.min((now - last) / 1000, .1); last = now; if (document.hidden) return; size();
  if (fly) { fly.k = Math.min(1, fly.k + dt / .7); const e = 1 - (1 - fly.k) ** 3; cam.position.lerpVectors(fly.p0, fly.p1, e); orbit.target.lerpVectors(fly.a0, fly.a1, e); if (fly.k >= 1) fly = null; dirty = true; }
  if (S.spin && D) { const q = cam.position.clone().sub(orbit.target), a = dt * .25; q.applyAxisAngle(new THREE.Vector3(0, 1, 0), a); cam.position.copy(orbit.target).add(q); dirty = true; }
  if (S.play && D) step(dt); orbit.update(); if (spray?.visible && toolG.visible && S.play) { spray.material.uniforms.t.value += dt; dirty = true; }
  if (dirty) { dirty = false; graph(); draw(); }
}
function nextGap(d) { const z = D.nG - (D.sector && cutting() ? 1 : 0), rk = D.a.ranks; if (D.head.kind === 'heat') return 0; const k = rk ? rk[S.gap] : S.gap, n = k + d; if (n < 0 || n >= z) return null; return rk ? rk.indexOf(n) : n; }
function step(dt) {
  if (tab === 'process') { S.t += dt * S.speed; const T = D.head.timing.t_end; if (S.t > T) { const g = nextGap(1); if (g === null || D.head.kind === 'heat') { S.t = 0; if (g === null) S.play = false; } else { S.t = 0; setGap(g, true); } } sync(); moment(); }
  else if (tab === 'build') { S.acc = (S.acc || 0) + dt * 12; if (S.acc >= 1) { S.built = Math.min(D.nG, S.built + Math.floor(S.acc)); S.acc = 0; if (S.built >= D.nG) S.play = false; sync(); states(); paintBuild(); } }
}
function setGap(g, follow) { const old = S.gap; S.gap = g; picks = []; if (S.show !== 'ring' || cutting()) build(); states(); moment(); sizes(); if (follow && (S.follow || S.sec !== 'off')) { const a = -(g - old) * D.alpha * (S.flip ? -1 : 1), ax = new THREE.Vector3(0, 1, 0); cam.position.applyAxisAngle(ax, a); orbit.target.applyAxisAngle(ax, a); } sync(); }
function paintBuild() {
  const b = D.head.buildup; if (!b) return; const k = S.built, tip = D.head.ring.gear_location, names = ['DL', tip].filter(n => b[n]), z = D.z, all = names.flatMap(n => b[n]), lo = Math.min(0, ...all), hi = Math.max(0, ...all), X = i => 34 + 176 * i / z, Y = v => 8 + 64 * (hi - v) / (hi - lo || 1), col = ['#7fb2ff', '#ffb067'];
  $('#mini').innerHTML = `<svg viewBox="0 0 270 92" role="img" aria-label="Mean diameter change against hardened gaps"><line x1="34" x2="210" y1="${Y(0)}" y2="${Y(0)}" stroke="#ffffff44"/>${names.map((n, i) => `<polyline fill="none" stroke="${col[i]}" stroke-opacity=".3" stroke-width="2" points="${b[n].map((v, j) => X(j) + ',' + Y(v)).join(' ')}"/><polyline fill="none" stroke="${col[i]}" stroke-width="2" points="${b[n].slice(0, k + 1).map((v, j) => X(j) + ',' + Y(v)).join(' ')}"/><circle cx="${X(k)}" cy="${Y(b[n][k])}" r="4" fill="${col[i]}"/>`).join('')}<text x="34" y="88">0</text><text x="210" y="88" text-anchor="end">${z} gaps</text></svg><div>${names.map((n, i) => `<p><i style="background:${col[i]}"></i>${n === 'DL' ? 'Raceway' : 'Tooth tips'} <b>${sg(b[n][k])} mm</b></p>`).join('')}</div>`;
}

// --- pictures and film ---------------------------------------------------------------------------------
function picture() {
  size(); draw(); const c = document.createElement('canvas'); c.width = canvas.width; c.height = canvas.height; const g = c.getContext('2d'), k = canvas.width / canvas.clientWidth, sans = '"Segoe UI",system-ui,sans-serif'; g.drawImage(canvas, 0, 0); g.scale(k, k); g.fillStyle = '#fff'; g.textBaseline = 'alphabetic'; g.font = `600 15px ${sans}`; g.fillText(args.title || '', 18, 30); g.font = `13px ${sans}`; g.fillStyle = '#ffd9a0'; g.fillText(args.label || '', 18, 50);
  if (cur.on) { const y = c.height / k - 262; g.drawImage($('#bar'), 18, y, 14, 220); g.fillStyle = '#fff'; g.font = `600 13px ${sans}`; g.fillText(`${cur.name} (${cur.unit})`, 18, y - 12); g.font = `12px ${sans}`; for (let i = 0; i <= 5; i++) g.fillText(fmt(cur.hi - (cur.hi - cur.lo) * i / 5), 40, y + 220 * i / 5 + 4); if (cur.iso > 0) g.fillText(`White line: ${cur.iso} HV`, 18, y + 242); }
  if (tab === 'build' && S.scale > 0 && D.Rn) { g.fillStyle = '#d5dbe2'; g.font = `12px ${sans}`; g.textAlign = 'right'; g.fillText(`Distortion drawn ${S.scale} times larger`, c.width / k - 18, c.height / k - 18); g.textAlign = 'left'; }
  if (tab === 'process') { g.fillStyle = '#d5dbe2'; g.font = `12px ${sans}`; g.textAlign = 'right'; g.fillText(`Gap ${S.gap + 1}, ${$('#phase').textContent.toLowerCase()}, ${S.t.toFixed(1)} s`, c.width / k - 18, c.height / k - 18); g.textAlign = 'left'; }
  if (!$('#plotBox').hidden) { const q = $('#plotBox'), x = q.offsetLeft, y = q.offsetTop; g.fillStyle = 'rgba(15,19,24,.88)'; g.fillRect(x, y, q.offsetWidth, q.offsetHeight); g.drawImage($('#plot'), x + 6, y + 6, 400, 190); }
  for (const e of lab.children) { if (e.hidden || !e.innerText.trim()) continue; const m = e.style.transform.match(/translate\(([-\d.]+)px, ?([-\d.]+)px\)/); if (!m) continue; const x = +m[1], y = +m[2], t = e.innerText.replace(/\n/g, '  '); g.font = `600 12px ${sans}`; const w = g.measureText(t).width; g.fillStyle = 'rgba(12,16,20,.82)'; g.fillRect(x - w / 2 - 7, y - 11, w + 14, 22); g.fillStyle = '#fff'; g.fillText(t, x - w / 2, y + 4); }
  return c;
}
const caption = () => tab === 'process' ? `${cur.on ? cur.name : 'Heating and spray'} at gap ${S.gap + 1}, ${S.t.toFixed(1)} s (${$('#phase').textContent.toLowerCase()})` : `${cur.on ? cur.name : 'Gear'}${tab === 'build' && S.scale ? `, distortion drawn ${S.scale} times larger` : ''}${tab === 'build' ? `, after ${D.sector ? 'all' : S.built} gaps` : ''}`;
const save = (url, n) => { const a = document.createElement('a'); a.href = url; a.download = n; a.click(); };
let rec = null; function film() { if (rec) { rec.stop(); return; } const m = ['video/mp4;codecs=avc1.42E01E', 'video/webm;codecs=vp9', 'video/webm'].find(t => window.MediaRecorder && MediaRecorder.isTypeSupported(t)); if (!m) return say('This browser cannot record video.'); const ch = []; rec = new MediaRecorder(canvas.captureStream(30), { mimeType: m, videoBitsPerSecond: 14e6 }); rec.ondataavailable = e => ch.push(e.data); rec.onstop = () => { save(URL.createObjectURL(new Blob(ch, { type: m })), 'gear.' + (m.includes('mp4') ? 'mp4' : 'webm')); rec = null; $('#film').classList.remove('on'); $('#film span').textContent = 'Record video'; }; rec.start(); $('#film').classList.add('on'); $('#film span').textContent = 'Stop recording'; }
let sayT; const say = t => { const e = $('#say'); e.textContent = t; e.hidden = false; clearTimeout(sayT); sayT = setTimeout(() => e.hidden = true, 2600); };

// --- controls ------------------------------------------------------------------------------------------
function sync() {
  if (!D) return; const k = D.head.kind; $$('#tabs button').forEach(b => { b.setAttribute('aria-pressed', b.dataset.t === tab); b.hidden = k === 'geometry' || (b.dataset.t === 'build' && k !== 'ring'); }); $('#tabs').hidden = k === 'geometry';
  const pr = tab === 'process', bu = tab === 'build'; $('#time').hidden = !(pr || bu && !D.sector); $('#pInfo').hidden = !pr; $('#mini').hidden = !bu || D.sector; $$('[data-for]').forEach(e => e.hidden = !e.dataset.for.split(' ').includes(k === 'geometry' ? 'geometry' : tab)); $('#scaleBox').hidden = !bu;
  const s = $('#seek'); if (pr) { s.max = D.head.timing.t_end; s.step = .05; s.value = S.t; } if (bu) { s.max = D.nG; s.step = 1; s.value = S.built; $('#clock').textContent = `${S.built} of ${D.nG} gaps`; } $('#play').textContent = S.play ? 'Pause' : 'Play'; $('#gapNo').textContent = `Gap ${S.gap + 1} of ${D.nG}`; $('#gapBox').hidden = !pr || k === 'heat'; $('#speedBox').hidden = !pr;
  const [g0, g1] = D.head.info.gear_layers; $('#at').max = g1 - g0 - 1; $('#at').value = S.at; $('#atV').textContent = (D.head.z[g0 + S.at] - D.head.z[g0]).toFixed(1) + ' mm'; $('#atBox').hidden = S.sec !== 'across'; $('#plotK').hidden = S.sec !== 'gap' || !D.a.f_HV; $('#secBox').hidden = $('#sizeBox').hidden = bu; if (bu) S.meas = false; $('#wedgeBox').hidden = S.show !== 'ring' || S.sec !== 'off' || D.sector; $('#body').parentElement.hidden = $('#dims').parentElement.hidden = D.sector; $('#views button').textContent = D.sector ? 'Whole part' : 'Whole gear'; $('#show button').textContent = D.sector ? 'Whole part' : 'Whole gear'; $('#wedge').max = D.z - 2; $('#wedgeV').textContent = S.wedge ? `${S.wedge} pitches` : 'closed'; $$('#sec button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.sec)); $$('#wire button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.wire)); $('#meas').setAttribute('aria-pressed', S.meas); $('#measT').hidden = !S.meas; $('#scaleV').textContent = S.scale ? `${S.scale}×` : 'off';
  for (const [id, key] of TOG) $(id).checked = S[key]; $$('#show button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.show)); $$('#look button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.look)); $('#scale').value = S.scale; $('#speed').value = S.speed;
}
const TOG = [['#sizes', 'sizes'], ['#plotOn', 'plot'], ['#ghost', 'ghost'], ['#dims', 'dims'], ['#body', 'body'], ['#machine', 'machine'], ['#spin', 'spin'], ['#flip', 'flip'], ['#follow', 'follow'], ['#isoOn', 'iso']]; S.follow = true;
/** The fields offered on a tab: hardening on Result, displacement on Distortion. */
function fieldList() {
  const a = D.a, shape = f => /^d\d$/.test(f), grp = {}; for (const [k, d] of Object.entries(FIELDS)) if (tab === 'build' ? shape(k) && D.Rn : !shape(k) && (k === 'steel' || a['f_' + k])) (grp[d[3]] ??= []).push(`<option value="${k}">${d[0]}</option>`);
  $('#field').innerHTML = Object.entries(grp).map(([g, o]) => `<optgroup label="${g}">${o.join('')}</optgroup>`).join(''); if (tab !== 'process' && !$(`#field option[value="${S.field}"]`)) { S.field = tab === 'build' ? 'd1' : 'HV'; S.lo = S.hi = null; } $('#field').value = S.field;
}
const flips = { result: true, build: true, process: false };
function setTab(t) { tab = t; S.flip = flips[t] && D.head.internal; S.play = t === 'process' && !shotsWanted; if (t === 'build') S.built = D.nG; if (t === 'build') S.sec = 'off'; picks = []; if (S.sec === 'across') S.flip = true; S.show = t === 'result' && !D.sector || S.sec !== 'off' ? 'five' : 'ring'; S.scale = 150; fieldList(); if (pin) { pin.remove(); pin = null; } build(); paint(); moment(); toolG.visible = t === 'process'; visible(); dims(); if (t === 'build') paintBuild(); sync(); }
$$('#tabs button').forEach(b => b.onclick = () => { setTab(b.dataset.t); if (S.sec !== 'off') view('sec'); else if (b.dataset.t === 'process') view('gap'); else view('iso'); });
$$('#views button').forEach(b => b.onclick = () => view(b.dataset.v)); $$('#show button').forEach(b => b.onclick = () => { if ((S.show === 'ring') !== (b.dataset.v === 'ring')) S.scale = b.dataset.v === 'ring' ? 150 : 25; S.show = b.dataset.v; build(); paint(); visible(); dims(); sync(); view(S.sec !== 'off' ? 'sec' : S.show === 'ring' ? 'iso' : 'gap'); });
$$('#look button').forEach(b => b.onclick = () => { S.look = b.dataset.v; paint(); sync(); });
const on = (id, f, ev = 'input') => $(id).addEventListener(ev, e => { f(e.target); sync(); });
on('#field', e => { S.field = e.value; S.lo = S.hi = null; $('#lo').value = $('#hi').value = ''; paint(); }, 'change'); on('#map', e => { S.map = e.value || null; paint(); }, 'change'); on('#bands', e => { S.bands = +e.value; paint(); }, 'change'); on('#lo', e => { S.lo = e.value === '' ? null : +e.value; paint(); }, 'change'); on('#hi', e => { S.hi = e.value === '' ? null : +e.value; paint(); }, 'change');
on('#scale', e => { S.scale = +e.value; paint(); visible(); sync(); }); let bt; const later = () => { clearTimeout(bt); bt = setTimeout(() => { build(); visible(); }, 60); }; on('#wedge', e => { S.wedge = +e.value; later(); }); on('#at', e => { S.at = +e.value; clearTimeout(bt); bt = setTimeout(() => { build(); sizes(); }, 30); });
/** Open a section: lengthwise through the gap or the tooth, or across the gear at a distance from the scan start. */
function section(v, keepView) { S.sec = v; picks = []; if (D.sector && cutting()) S.gap = Math.min(S.gap, D.nP - 1); if (v !== 'off') { if (S.show === 'ring') S.show = 'five'; if (v === 'across') { S.flip = true; if (!S.at) S.at = Math.round((D.head.info.gear_layers[1] - D.head.info.gear_layers[0]) / 2); } else if (tab !== 'process') S.flip = flips[tab] && D.head.internal; } else { S.flip = flips[tab] && D.head.internal; if (tab === 'process' || D.head.kind === 'geometry' || D.sector) S.show = 'ring'; } visible(); build(); paint(); moment(); dims(); sync(); if (!keepView) view(v === 'off' ? (tab === 'process' ? 'gap' : 'iso') : 'sec'); }
$$('#sec button').forEach(b => b.onclick = () => section(b.dataset.v)); $$('#wire button').forEach(b => b.onclick = () => { S.wire = b.dataset.v; build(); sync(); });
$('#meas').onclick = () => { S.meas = !S.meas; picks = []; if (pin) { pin.remove(); pin = null; } sizes(); sync(); };
for (const [id, k] of TOG) on(id, e => { S[k] = e.checked; for (const o of ringG.userData.ghost) if (o) o.visible = S.ghost; if (k === 'iso') paint(); if (k === 'body') { build(); if (S.show === 'ring') view('iso'); } visible(); moment(); dims(); if (k === 'flip' && S.sec !== 'off') view('sec'); else if (k === 'flip') { flips[tab] = S.flip; view(S.show === 'ring' && tab !== 'process' ? 'iso' : 'gap'); } }, 'change');
on('#seek', e => { if (tab === 'process') { S.t = +e.value; moment(); } else { S.built = +e.value; states(); paintBuild(); } }); on('#speed', e => S.speed = +e.value, 'change'); $('#play').onclick = () => { S.play = !S.play; if (S.play && tab === 'build' && S.built >= D.nG) S.built = 0; if (S.play && tab === 'process' && S.t >= D.head.timing.t_end - .1) S.t = 0; sync(); };
$('#prev').onclick = () => { const g = nextGap(-1); if (g !== null) setGap(g, true); }; $('#next').onclick = () => { const g = nextGap(1); if (g !== null) setGap(g, true); };
$('#png').onclick = () => { save(picture().toDataURL('image/png'), 'gear.png'); }; $('#film').onclick = film; $('#rep').onclick = () => { send({ id: Date.now(), png: picture().toDataURL('image/jpeg', .9), caption: caption() }); say('Picture added to the report'); };
$('#full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : $('#app').requestFullscreen().catch(() => say('Full screen is blocked here.'));
$('#hide').onclick = () => { const h = $('#panel').classList.toggle('closed'); $('#hide').textContent = h ? 'Show controls' : 'Hide controls'; };
let dn; canvas.addEventListener('pointerdown', e => dn = [e.clientX, e.clientY]); canvas.addEventListener('pointerup', e => { if (dn && Math.hypot(e.clientX - dn[0], e.clientY - dn[1]) < 4 && e.button === 0) pick(e); });
new ResizeObserver(() => { size(); dirty = true; }).observe(canvas);

// --- loading and the Streamlit connection -----------------------------------------------------------------
let token0 = false;
async function load(src) {
  $('#wait').hidden = false; try { const r = await fetch(src); if (!r.ok) throw new Error(r.status); show(unpack(await r.arrayBuffer())); } catch (e) { console.error(e); $('#wait').textContent = 'The 3D file could not be loaded.'; return; } $('#wait').hidden = true;
}
function show(q) {
  { const [g0, g1] = q.head.info.gear_layers, H = q.head; q.nl = g1 - g0; q.mid = (H.gear_zone[0] + H.gear_zone[1]) / 2; q.band = H.band; }
  const same = D && D.head.internal === q.head.internal && Math.abs(D.head.r_root / q.head.r_root - 1) < .3 && D.head.kind === q.head.kind && !D.head.sector === !q.head.sector && (!q.head.sector || Math.abs(D.head.sector.teeth / D.head.ring.teeth * q.head.ring.teeth / q.head.sector.teeth - 1) < .1); for (const k of ['uBasis', 'uCoef', 'uF', 'uT1', 'uT2', 'uHv1', 'uOx', 'uTemper']) { U[k].value?.dispose(); U[k].value = blank(); }
  D = q; const a = D.a, h = D.head; D.n = a.p.length / 3; D.z = h.ring.teeth; D.alpha = 2 * Math.PI / D.z; D.sector = !!h.sector; D.nP = D.sector ? h.sector.teeth : D.z; D.nG = D.sector ? D.nP + 1 : D.z; D.ends = D.sector && a.cend.some(x => x); D.off = D.sector ? D.nP * D.alpha / 2 : 0; root.rotation.z = D.off; D.Rn = (a.cP || a.cU)?.shape[1] || 0; if (D.sector) S.body = false; D.rng = {}; D.fieldTex = null; U.uN.value = D.n; S.gap = 0; S.t = 0; S.built = 0; S.play = false; S.wedge = 0; $('#wedge').value = 0; picks = []; S.sec = 'off'; S.at = 0; if (pin) { pin.remove(); pin = null; }
  if (D.Rn) { const rows = D.sector ? D.nP + 1 : D.z; D.coef = a.cP ? new Float32Array(a.cP) : new Float32Array(rows * D.Rn); U.uBasis.value = vec3tex(a.B); U.uCoef.value = tex(D.coef, D.Rn, rows, THREE.RedFormat, THREE.FloatType); if (a.temper) U.uTemper.value = vec3tex(a.temper); }
  if (a.T1) { U.uT1.value = scalar(a.T1); if (a.T2) U.uT2.value = scalar(a.T2); U.uHv1.value = scalar(a.hv1); U.uOx.value = scalar(a.f_Tmax); D.Tpeak = values('Tmax')[1]; U.uAmb.value = h.process.initial_temperature; U.uHv0.value = values('HV')[0]; }
  const first = !token0; token0 = true; tab = 'result'; S.flip = flips.result && h.internal; if (h.kind === 'geometry' || D.sector) S.show = 'ring'; else if (!same || first) S.show = 'five'; fieldList();
  machine(); build(); paint(); toolG.visible = false; visible(); dims(); sync(); size(); if (!same) view('iso', true); dirty = true;
}
const send = v => parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setComponentValue', value: v, dataType: 'json' }, '*');
window.addEventListener('message', e => { const m = e.data; if (!m || m.type !== 'streamlit:render') return; const a = m.args, old = args; args = a; document.documentElement.style.setProperty('--h', (a.height || 640) + 'px'); parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setFrameHeight', height: a.height || 640 }, '*'); $('#label').textContent = a.label || ''; $('#title').textContent = a.title || ''; $('#rep').hidden = !a.report; if (a.src !== token) { token = a.src; load(a.src); } else if (D && JSON.stringify(a.dims) !== JSON.stringify(old.dims)) dims(); });
$('#map').innerHTML = '<option value="">Automatic</option>' + MAPS.map(m => `<option value="${m}">${{ steel: 'Steel to yellow', thermal: 'Purple to yellow', heat: 'Heat', viridis: 'Violet to yellow', bluered: 'Blue to red', rainbow: 'Rainbow' }[m]}</option>`).join('');
requestAnimationFrame(tick); parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:componentReady', apiVersion: 1 }, '*');
window.__v = { moment, graph, section, sizes, zone, S, U, view, setTab, show, sync, get D() { return D; }, moment, setGap, build, paint, visible, dims, states, draw, picture, cam, orbit, set args(a) { args = a; }, load };
