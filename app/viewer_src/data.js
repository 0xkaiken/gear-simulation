// Reads the packed field file and cuts surfaces out of the hexahedral mesh.
export function unpack(buf) {
  const n = new DataView(buf).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n))), a = {};
  const T = { float32: Float32Array, float16: Uint16Array, uint32: Uint32Array, uint16: Uint16Array };
  for (const [k, d] of Object.entries(head.arrays)) { const c = d.shape.reduce((x, y) => x * y, 1); a[k] = new T[d.dtype](buf, 4 + n + d.offset, c); a[k].shape = d.shape; a[k].half = d.dtype === 'float16'; }
  return compat({ head, a });
}
/** Files written before solver 0.5 carry grid rows and columns instead of side, cgear, cturn and clayer. */
function compat(D) {
  const { a, head: h } = D; if (a.side) return D; const nc = h.info.nc, n = a.p.length / 3, ne = a.hex.length / 8, band = Math.max(h.ring.module, 12), [g0, g1] = h.info.gear_layers, dep = [];
  a.side = new Uint16Array(n); for (let i = 0; i < n; i++) { a.side[i] = a.col[i] === 0 ? 1 : a.col[i] === nc - 1 ? 2 : 0; if (!a.col[i]) dep[a.row[i]] = Math.abs(Math.hypot(a.p[3 * i], a.p[3 * i + 1]) - h.r_root); }
  let rg = h.info.j_root; while (rg > 0 && dep[rg] < band) rg--; h.band = dep[rg]; a.cgear = new Uint16Array(ne); a.clayer = new Uint16Array(ne); a.cturn = new Float32Array(ne);
  for (let e = 0; e < ne; e++) { let l = 1e9, c = 1e9, r = 1e9; for (let k = 0; k < 8; k++) { const i = a.hex[8 * e + k]; l = Math.min(l, a.layer[i]); c = Math.min(c, a.col[i]); r = Math.min(r, a.row[i]); } a.clayer[e] = l; a.cturn[e] = (c + .5) / (nc - 1); a.cgear[e] = l >= g0 && l < g1 && r >= rg ? 1 : 0; }
  return D;
}
const HF = (() => { const t = new Float32Array(65536); for (let i = 0; i < 65536; i++) { const s = i & 0x8000 ? -1 : 1, e = (i >> 10) & 31, f = i & 1023; t[i] = e === 0 ? s * f * 2 ** -24 : e === 31 ? (f ? NaN : s * Infinity) : s * (1 + f / 1024) * 2 ** (e - 15); } return t; })();
export const half = v => HF[v];
export function toFloat(h) { const o = new Float32Array(h.length); for (let i = 0; i < h.length; i++) o[i] = HF[h[i]]; return o; }

const F = [[0, 1, 4, 2], [3, 5, 7, 6], [0, 1, 5, 3], [2, 4, 7, 6], [0, 2, 6, 3], [1, 4, 7, 5]];
/** Outer faces of the cells e for which keep(e) is true, with smooth normals and feature edges.
 *  Faces that a section has opened, that is where the next cell fulfils base(e) but not keep(e), come in idxS. */
export function skin(D, keep, base) {
  const { p, hex, side, mirror } = D.a, ne = hex.length / 8, N = p.length / 3, seen = new Map(), open = new Set(), fk = q => { const s = [...q].sort((x, y) => x - y); return (s[0] * N + s[1]) * N + s[2]; }, P = i => [p[3 * i], p[3 * i + 1], p[3 * i + 2]];
  for (let e = 0; e < ne; e++) {
    if (!keep(e)) { if (base?.(e)) for (const f of F) open.add(fk(f.map(i => hex[8 * e + i]))); continue; } const h = hex.subarray(8 * e, 8 * e + 8);
    let cx = 0, cy = 0, cz = 0; for (const i of h) { cx += p[3 * i] / 8; cy += p[3 * i + 1] / 8; cz += p[3 * i + 2] / 8; }
    for (const f of F) { const q = [h[f[0]], h[f[1]], h[f[2]], h[f[3]]], k = fk(q); if (seen.has(k)) seen.set(k, null); else seen.set(k, [q, cx, cy, cz]); }
  }
  const quads = [], nor = [], at = new Map();
  for (const v of seen.values()) {
    if (!v) continue; const [q, cx, cy, cz] = v, a = P(q[0]), b = P(q[1]), c = P(q[2]), d = P(q[3]);
    const u = [c[0] - a[0], c[1] - a[1], c[2] - a[2]], w = [d[0] - b[0], d[1] - b[1], d[2] - b[2]]; let n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const L = Math.hypot(...n) || 1; n = n.map(x => x / L); const m = [0, 1, 2].map(i => (a[i] + b[i] + c[i] + d[i]) / 4 - [cx, cy, cz][i]);
    if (n[0] * m[0] + n[1] * m[1] + n[2] * m[2] < 0) { q.reverse(); n = n.map(x => -x); }
    const i = quads.length; quads.push(q); nor.push(n); for (const x of q) { if (!at.has(x)) at.set(x, []); at.get(x).push(i); }
  }
  const pos = [], nr = [], nid = [], mir = [], idx = [], idxL = [], idxR = [], idxS = [], ids = new Map(), cs = Math.cos(32 * Math.PI / 180);
  const vert = (x, f) => { const n0 = nor[f], s = [0, 0, 0]; for (const g of at.get(x)) { const n = nor[g]; if (n[0] * n0[0] + n[1] * n0[1] + n[2] * n0[2] > cs) for (let i = 0; i < 3; i++) s[i] += n[i]; } const L = Math.hypot(...s); const k = x + '|' + s.map(v => Math.round(v / L * 60)).join(); let j = ids.get(k); if (j === undefined) { j = nid.length; ids.set(k, j); pos.push(...P(x)); nr.push(s[0] / L, s[1] / L, s[2] / L); nid.push(x); mir.push(mirror[x]); } return j; };
  quads.forEach((q, f) => { const [a, b, c, d] = q.map(x => vert(x, f)); (q.every(x => side[x] === 1) ? idxL : q.every(x => side[x] === 2) ? idxR : open.has(fk(q)) ? idxS : idx).push(a, b, c, a, c, d); });
  const ed = new Map(), mesh = [], feat = [];
  quads.forEach((q, f) => { for (let i = 0; i < 4; i++) { const a = q[i], b = q[(i + 1) % 4], k = a < b ? a * N + b : b * N + a; if (ed.has(k)) ed.get(k).push(f); else ed.set(k, [f]); } });
  for (const [k, f] of ed) {
    const a = Math.floor(k / N), b = k % N; mesh.push(a, b);
    const n0 = nor[f[0]], sharp = f.length < 2 || f.some(g => n0[0] * nor[g][0] + n0[1] * nor[g][1] + n0[2] * nor[g][2] < cs);
    if (sharp) feat.push(a, b, side[a] === 1 && side[b] === 1 ? 1 : side[a] && side[b] ? 2 : 0);
  }
  const lines = L => { const o = { pos: [], nid: [], mir: [] }; for (const x of L) { o.pos.push(...P(x)); o.nid.push(x); o.mir.push(mirror[x]); } return o; };
  const inner = [], cutL = [], cutR = []; for (let i = 0; i < feat.length; i += 3) (feat[i + 2] === 1 ? cutL : feat[i + 2] ? cutR : inner).push(feat[i], feat[i + 1]);
  return { pos, nr, nid, mir, idx, idxL, idxR, idxS, mesh: lines(mesh), feat: lines(inner), cutL: lines(cutL), cutR: lines(cutR), faces: quads.length };
}
