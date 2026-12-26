// Shared vertex code: the ring is one tooth pitch drawn many times. Displacement of pitch p at node n is
// sum over r of coef(p, r) * basis(r, n); fields and temperature frames are read from textures by node number.
export const W = 2048;
export const COMMON = /* glsl */`
precision highp float; precision highp int; precision highp sampler2D;
attribute float aNid; attribute float aMir; attribute vec4 iSt;
uniform sampler2D uBasis, uCoef, uF, uT1, uT2, uHv1, uOx, uTemper;
uniform int uN, uR, uKind, uComp; uniform float uScale, uFr1, uFr2, uHv0, uTemperOn, uAmb;
varying float vVal, vOk, vTemp, vOx;
ivec2 at(int i){ return ivec2(i % ${W}, i / ${W}); }
vec3 dispCyl(int n, int p){
  vec3 d = vec3(0.0);
  for (int r = 0; r < uR; r++) d += texelFetch(uCoef, ivec2(r, p), 0).r * texelFetch(uBasis, at(r * uN + n), 0).xyz;
  if (uTemperOn > 0.5) d += texelFetch(uTemper, at(n), 0).xyz;
  return d;
}
float frameT(sampler2D s, float f, int n){
  int a = int(floor(f)); float w = f - float(a);
  return mix(texelFetch(s, at(a * uN + n), 0).r, texelFetch(s, at((a + 1) * uN + n), 0).r, w);
}
// iSt: x pitch number, y state (0 cold, 1 first heat, 2 between, 3 second heat, 4 done), z mirrored now, w mirrored at the end
vec3 fields(vec3 pos){
  int n = int(aNid + 0.5), m = int(aMir + 0.5), p = int(iSt.x + 0.5); float s = iSt.y; int now = iSt.z > 0.5 ? m : n, fin = iSt.w > 0.5 ? m : n;
  vec3 d = vec3(0.0); if (uR > 0) d = dispCyl(n, p);
  vTemp = uAmb; if (s > 0.5 && s < 1.5) vTemp = frameT(uT1, uFr1, now); else if (s > 2.5 && s < 3.5) vTemp = frameT(uT2, uFr2, now);
  vOk = 1.0; vVal = 0.0;
  float ox = texelFetch(uOx, at(fin), 0).r; vOx = s > 3.5 ? ox : s > 1.5 ? texelFetch(uOx, at(now), 0).r : 0.0; if (s > 2.5 && s < 3.5) vOx = max(texelFetch(uOx, at(now == n ? m : n), 0).r, 0.0);
  if (uKind == 1) { vVal = texelFetch(uF, at(fin), 0).r; vOk = s > 3.5 && vVal > -9.0e3 ? 1.0 : 0.0; }
  else if (uKind == 2) { vec3 q = d * 1000.0; vVal = uComp == 0 ? length(q) : uComp == 1 ? q.x : uComp == 2 ? q.z : q.y; }
  else if (uKind == 3) vVal = vTemp;
  else if (uKind == 4) vVal = s > 3.5 ? texelFetch(uF, at(fin), 0).r : s > 2.5 ? texelFetch(uHv1, at(now == n ? m : n), 0).r : s > 1.5 ? texelFetch(uHv1, at(now), 0).r : uHv0;
  else vOk = 0.0;
  float r = length(pos.xy); vec2 er = pos.xy / r, et = vec2(er.y, -er.x);
  return vec3(er * d.x + et * d.y, d.z) * uScale;
}`;
export const LINE_VS = COMMON + /* glsl */`
void main(){ vec3 q = position + fields(position); vec4 mv = modelViewMatrix * instanceMatrix4() * vec4(q, 1.0); mv.xyz *= 0.9995; gl_Position = projectionMatrix * mv; }`;
export const LINE_FS = /* glsl */`uniform vec3 uCol; uniform float uAlpha; void main(){ gl_FragColor = vec4(uCol, uAlpha); }`;
export const FRAG_HEAD = /* glsl */`
uniform sampler2D uMap; uniform float uLo, uHi, uBands, uIso, uFlat, uGlow; uniform int uKind;
varying float vVal, vOk, vTemp, vOx;
vec3 cmap(float v){ float x = clamp((v - uLo) / max(uHi - uLo, 1e-9), 0.0, 1.0); if (uBands > 0.5) x = (min(floor(x * uBands), uBands - 1.0) + 0.5) / uBands; return texture2D(uMap, vec2(x * 0.99609375 + 0.001953125, 0.5)).rgb; }
// colour of glowing steel; brightness rises steeply with temperature as the eye sees it
vec3 glow(float T){ float x = clamp((T - 480.0) / 720.0, 0.0, 1.2); vec3 c = mix(vec3(0.55, 0.015, 0.0), vec3(1.0, 0.22, 0.02), smoothstep(0.0, 0.55, x)); c = mix(c, vec3(1.0, 0.62, 0.22), smoothstep(0.5, 1.0, x)); return c * pow(x, 1.6) * 3.2; }
vec3 oxide(float T){ vec3 steel = vec3(0.60, 0.61, 0.63); vec3 c = mix(steel, vec3(0.62, 0.50, 0.30), smoothstep(190.0, 250.0, T)); c = mix(c, vec3(0.34, 0.24, 0.36), smoothstep(255.0, 290.0, T)); c = mix(c, vec3(0.16, 0.24, 0.40), smoothstep(290.0, 330.0, T)); c = mix(c, vec3(0.25, 0.26, 0.28), smoothstep(360.0, 560.0, T)); return c; }
`;
