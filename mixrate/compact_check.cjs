// node compact_check.cjs R62 < schedule.json
// Structural check only. Input is one array of physical batches in launch order.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {createHash} = require('node:crypto');
const {join} = require('node:path');

function header(root) {
  const raw = readFileSync(join(root, 'targets.json'));
  assert.equal(createHash('sha256').update(raw).digest('hex'),
    '36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567');
  const {arms, schedule} = JSON.parse(raw);
  const keep = new Set(Object.keys(arms).filter(k => k === 'q0' || arms[k].case[2] === '0132'));
  assert.equal(keep.size, 7);
  const prefix = schedule.slice(0, 78).filter(([phase, , , tag]) => phase === 'layout' || keep.has(tag));
  assert.deepEqual(['layout', 'warm', 'screen'].map(k => prefix.filter(r => r[0] === k).length),
    [13, 7, 28]);
  return prefix;
}

function check(rows, prefix) {
  assert(Array.isArray(rows) && rows.length === 227);
  assert.deepEqual(rows.slice(0, prefix.length), prefix);
  const layers = new Map();
  const five = new Uint8Array(2 * 32);
  const triples = new Uint8Array(2 * 4 * 8);
  const positions = new Uint8Array(2 * 8 * 2);
  let cursor = prefix.length, primers = 0, scored = 0, cross = 0;
  while (cursor < rows.length) {
    const [, index, side] = rows[cursor];
    assert(Number.isInteger(index) && index >= 3 && index <= 10 && (side === 0 || side === 1));
    const key = 2 * index + side;
    assert(!layers.has(key));
    function consume(phase) {
      const row = rows[cursor++];
      assert(Array.isArray(row) && row.length === 5);
      const tag = row[3];
      assert(tag === 'pick' || tag === 'q0');
      assert.deepEqual(row, [phase, index, side, tag, 4]);
      return Number(tag === 'pick');
    }
    const start = cursor;
    while (rows[cursor]?.[0] === 'prime') consume('prime');
    const lead = cursor - start;
    assert(lead === 3 || lead === 4);
    primers += lead;
    const sequence = [];
    for (let pos = 0; pos < 8; ++pos) {
      const i = cursor, bit = consume('holdout');
      sequence.push(bit);
      // Scan the real predecessors. With three primers, the fourth lag of
      // the first score comes from the preceding physical batch, not a wrap.
      if (i - 4 < start) {
        assert.equal(rows[i - 4][0], 'holdout');
        ++cross;
      }
      let word = 0;
      for (let j = i - 4; j <= i; ++j) {
        const tag = rows[j][3];
        assert(tag === 'q0' || tag === 'pick');
        word = 2 * word + Number(tag === 'pick');
      }
      ++five[side * 32 + word];
      ++triples[side * 32 + 8 * (pos % 4) + (word & 7)];
      ++positions[side * 16 + 2 * pos + bit];
      ++scored;
    }
    assert.equal(sequence.filter(Boolean).length, 4);
    layers.set(key, sequence);
  }
  for (let n = 3; n <= 10; ++n) {
    assert.deepEqual(layers.get(2 * n).slice().reverse(), layers.get(2 * n + 1));
  }
  assert(five.every(v => v === 2));
  assert(triples.every(v => v === 2));
  assert(positions.every(v => v === 4));
  const launches = rows.reduce((n, r) => n + r[4], 0);
  assert.deepEqual([layers.size, primers, scored, cross, launches], [16, 51, 128, 13, 848]);
  return {batches: rows.length, launches, layout: 13, warm: 7, screen: 28,
    layers: layers.size, primers, holdout: scored, cross_layer_histories: cross,
    reversed_pairs: 8, five_word_cells: five.length, three_word_cells: triples.length,
    position_cells: positions.length};
}

try {
  assert.equal(process.argv.length, 3);
  const prefix = header(process.argv[2]);
  console.log(JSON.stringify(check(JSON.parse(readFileSync(0, 'utf8')), prefix)));
} catch {
  console.error('Expected the pinned R62 directory and a valid compact schedule on stdin.');
  process.exitCode = 1;
}
