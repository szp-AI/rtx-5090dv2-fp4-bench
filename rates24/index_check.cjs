// Node 24, CPU only. No SASS, compiler output, or input files are needed.
// Hash six little-endian uint32 values per FP32 store, ordered by flat
// thread ID, then output byte offset. All offsets are relative to the
// corresponding kernel argument. The final field is a word index, not bytes.
'use strict';
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');

const GROUPS = 170, THREADS = 8 * 32, STORES = 24 * 4, RECORD = 6 * 4;
const WORDS = GROUPS * 3 * 128 * 64;
assert.equal(GROUPS * THREADS * STORES, WORDS);
for (const [grid, block] of [[680, 64], [340, 128], [170, 256]]) {
  assert.equal(grid * block, GROUPS * THREADS);
  assert.equal(block % 32, 0);
}

function digest(split) {
  const hash = createHash('sha256');
  // An eight-warp group owns three consecutive panels. Arrange just one
  // group at a time and stream it to the hash in global thread order.
  const buffer = Buffer.allocUnsafe(THREADS * STORES * RECORD);
  const counts = new Uint8Array(THREADS);
  const halves = new Uint8Array(THREADS * 4);
  let words = 0;
  for (let group = 0; group < GROUPS; ++group) {
    counts.fill(0);
    halves.fill(0);
    // Walk dense output addresses in ascending order. Each thread thereby
    // receives its own sorted subsequence, independent of instruction order.
    for (let part = 0; part < 3; ++part) {
      const panel = group * 3 + part;
      const panelBase = panel * 3 * 16 * 32 * 16; // uint4 panels, K128 plane zero
      const descBase = panel * 9 * 4;             // eight masks, one shared scale
      for (let y = 0; y < 128; ++y) {
        const fr = y >> 4;
        // Split assigns quadrants of panels 0 and 1 to disjoint half-groups.
        // All other panels use eight rectangles of 32 rows by 32 columns.
        const pair = split && part < 2 ? 2 * part + (y >> 6) : y >> 5;
        for (let x = 0; x < 64; ++x) {
          const fc = x >> 3;
          const warp = 2 * pair + (x >> 5);
          const lane = 4 * (y & 7) + ((x & 7) >> 1);
          const thread = 32 * warp + lane;
          const h = 2 * ((y >> 3) & 1) + (x & 1);
          const slot = counts[thread]++;
          assert(slot < STORES);
          ++halves[thread * 4 + h];
          const at = (thread * STORES + slot) * RECORD;
          const out = 4 * (panel * 8192 + 64 * y + x);
          assert.equal(out, 4 * words++);
          if (slot) assert(buffer.readUInt32LE(at - RECORD + 16) < out);
          buffer.writeUInt32LE(panelBase + 16 * (32 * fr + lane), at);
          buffer.writeUInt32LE(panelBase + 16 * (32 * (8 + fc) + lane), at + 4);
          buffer.writeUInt32LE(descBase + 4 * fr, at + 8);
          buffer.writeUInt32LE(descBase + 4 * 8, at + 12);
          buffer.writeUInt32LE(out, at + 16);
          buffer.writeUInt32LE(h, at + 20);
        }
      }
    }
    assert(counts.every(n => n === STORES));
    assert(halves.every(n => n === 24));
    hash.update(buffer);
  }
  assert.equal(words, WORDS);
  return hash.digest('hex');
}

const sha256 = {split: digest(true), even: digest(false)};
assert.notEqual(sha256.split, sha256.even);
console.log(JSON.stringify({threads: GROUPS * THREADS, per_thread: STORES,
  words: WORDS, bytes: WORDS * RECORD, sha256}));
