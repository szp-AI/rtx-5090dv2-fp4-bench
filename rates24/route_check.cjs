'use strict';
// Read {routes: {split: [...], even: [...]}} on stdin. No CUDA dependency.
const {readFileSync} = require('node:fs');
const WORDS = 510 * 128 * 64;

function need(ok, why) {
  if (!ok) throw new Error(why);
}

function audit(route, split) {
  need(Array.isArray(route) && route.length === 8 * 24, 'route length');
  for (const item of route) {
    need(Array.isArray(item) && item.length === 3 && item.every(Number.isSafeInteger),
         'fragment coordinates');
  }
  const seen = new Uint8Array(WORDS);
  const inputs = Array.from({length: 8*32}, () =>
    [new Set(), new Set(), new Set(), new Set()]);
  let words = 0;
  // Invert every linear FP32 output address, including the panel and group.
  for (let dst = 0; dst < WORDS; ++dst) {
    const tile = dst >>> 13, panel = tile % 3, group = (tile - panel) / 3;
    const y = (dst >>> 6) & 127, x = dst & 63;
    const r = y >>> 4, c = x >>> 3;
    const lane = ((y & 7) << 2) | ((x >>> 1) & 3);
    const h = ((y >>> 2) & 2) | (x & 1);
    const large = split && panel !== 2;
    const warp = large ? 4*panel + 2*(r >>> 2) + (c >>> 2)
                       : 2*(r >>> 1) + (c >>> 2);
    const j = large ? 4*(r & 3) + (c & 3) : 8*panel + 4*(r & 1) + (c & 3);
    const slot = 24*warp + j;
    const entry = route[slot];
    need(entry[0] === panel && entry[1] === r && entry[2] === c, 'owner mismatch');
    const owner = ((group * 192 + slot)*32 + lane)*4 + h;
    need(seen[owner] === 0, 'duplicate or out-of-range owner');
    seen[owner] = 1;
    // Apply the forward m16n8 FP32 store formula to the supplied route.
    const row = 16*entry[1] + Math.floor(lane/4) + 8*Math.floor(h/2);
    const col = 8*entry[2] + 2*(lane%4) + h%2;
    need((3*group + entry[0])*8192 + 64*row + col === dst, 'store mismatch');
    ++words;
    // Each subsequent group is a translation by three panels. Count distinct
    // K128 vector and descriptor addresses separately within each warp/lane.
    if (group === 0 && h === 0) {
      const s = inputs[warp*32 + lane];
      s[0].add((48*tile+r)*32 + lane);
      s[1].add((48*tile+8+c)*32 + lane);
      s[2].add(9*tile+r);
      s[3].add(9*tile+8); // both scale operands share this descriptor
    }
  }
  need(!seen.includes(0), 'unassigned owner');
  const counts = inputs[0].map(s => s.size);
  for (const sets of inputs) {
    need(sets.every((s,i) => s.size === counts[i]), 'nonuniform address counts');
  }
  return [words, ...counts.map(n => n*8)];
}

try {
  const {routes} = JSON.parse(readFileSync(0, 'utf8'));
  const result = {split: audit(routes.split, true), even: audit(routes.even, false)};
  process.stdout.write(JSON.stringify(result) + '\n');
} catch (error) {
  process.stderr.write('route_check: ' + error.message + '\n');
  process.exitCode = 1;
}
