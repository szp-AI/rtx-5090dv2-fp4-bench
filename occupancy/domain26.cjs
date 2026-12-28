'use strict';
// CPU-only conservative byte domain of the R40 structured stream.
// Source reviewed: r40/host.c, SHA-256
// dc976d13db1e333ba7ba6e00bd2673f94f360c93a80032ce00aca626dcc1207c
// No CUDA, DLL, seed, input file or installed reference is needed.
const assert = require('node:assert/strict');

const wire = new Set();
const result = new Set();
const ascending = s => [...s].sort((x, y) => x - y);
const bit = (mask, j) => (mask >>> j) & 1;

// A K128 word contains eight nibbles. Each K64 representation instead
// contributes one nibble per byte, occupying bits 2 through 5.
function k128(nibbles) {
  assert.equal(nibbles.length, 8);
  for (let j = 0; j < 8; j += 2) wire.add(nibbles[j] | (nibbles[j+1] << 4));
}
function k64(nibbles, positions) {
  for (const j of positions) wire.add(nibbles[j] << 2);
}

// sa[] supplies magnitude one and a sign bit. a64() reads each half
// in order 0,2,1,3. Allow all signs independently, including unused ones.
for (let signs = 0; signs < 256; signs++) {
  const a = Array.from({length: 8}, (_, j) => 1 + 8 * bit(signs, j));
  k128(a);
  k64(a, [0, 2, 1, 3, 4, 6, 5, 7]);
}

// Enumerate all six two-of-four masks. The complementary mask uses the
// two remaining byte positions. Within each byte both nibbles belong to
// the same half. Magnitudes and signs may vary independently by coordinate.
const positions = [0, 1, 2, 3];
for (const lo of positions) for (const hi of positions) {
  if (lo >= hi) continue;
  const order = [lo, hi, ...positions.filter(j => j !== lo && j !== hi)];
  for (const p of [0, 2]) {
    const code = order[p] | (order[p+1] << 2);
    wire.add(code * 0x11); // Each descriptor byte repeats the same mask.
  }
  const b = Array(8);
  for (let state = 0; state < 65536; state++) {
    for (let j = 0; j < 8; j++) {
      const slot = 2 * order[j >>> 1] + (j & 1);
      b[slot] = 1 + bit(state, 2*j) + 8 * bit(state, 2*j+1);
    }
    k128(b);
    k64(b, [0, 2, 4, 6, 1, 3, 5, 7]); // b64(w), b64(w >> 4)
  }
}
wire.add(0x7f); // desc[8] = 0x7f7f7f7f.

// Exactly 64 terms from {-2,-1,1,2}. Keep zero even though the prepared
// spectra exclude it. This is a superset of outputs for the stream only.
let sums = new Set([0]);
for (let i = 0; i < 64; i++) {
  const next = new Set();
  for (const x of sums) for (const y of [-2, -1, 1, 2]) next.add(x + y);
  sums = next;
}
assert.deepEqual(ascending(sums), Array.from({length: 257}, (_, i) => i - 128));
const fp = Buffer.alloc(4);
for (const x of sums) {
  fp.writeFloatLE(x * 16384);
  for (const byte of fp) result.add(byte);
}
const possible_fill = Array.from({length: 256}, (_, i) => i)
  .filter(b => b !== 0x96 && !wire.has(b) && !result.has(b));
assert(possible_fill.includes(0xa5));
console.log(JSON.stringify({wire: ascending(wire), result: ascending(result), possible_fill}));
