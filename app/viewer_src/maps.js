const S = {
  steel: ['#4a5663','#41707f','#389091','#5cb189','#a6cb70','#f0dd66','#fff7c9'],
  thermal: ['#0d0887','#46039f','#7201a8','#9c179e','#bd3786','#d8576b','#ed7953','#fb9f3a','#fdca26','#f0f921'],
  heat: ['#1b2a41','#23395d','#39517a','#7a4a5d','#b23a2e','#e0561f','#f58a1f','#fdc04a','#fff3c4'],
  viridis: ['#440154','#482878','#3e4989','#31688e','#26828e','#1f9e89','#35b779','#6ece58','#b5de2b','#fde725'],
  bluered: ['#1f4e9c','#4a7fc4','#8fb3dc','#cfdbe8','#ececec','#efd0c4','#e39a80','#cf5a45','#a11d2b'],
  rainbow: ['#0000ff','#0070ff','#00c8ff','#00ffc8','#00ff40','#9dff00','#ffff00','#ffb000','#ff5a00','#ff0000']
};
const h = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
export const MAPS = Object.keys(S);
export function table(name) {                     // 256 RGBA bytes, straight interpolation of the stops
  const s = S[name].map(h), o = new Uint8Array(1024);
  for (let i = 0; i < 256; i++) { const x = i / 255 * (s.length - 1), k = Math.min(Math.floor(x), s.length - 2), w = x - k; for (let j = 0; j < 3; j++) o[4 * i + j] = Math.round(s[k][j] * (1 - w) + s[k + 1][j] * w); o[4 * i + 3] = 255; }
  return o;
}
