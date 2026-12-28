// Offline only. Pipe a JSON array of 1,286 physical schedule rows into stdin.
'use strict';
const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const pairs = [[14, 29], [14, 0]];

function add(hist, key) {
  hist.set(key, (hist.get(key) || 0) + 1);
}

function matches([a, b]) {
  let sum = 0;
  for (const [key, count] of a) sum += Math.min(count, b.get(key) || 0);
  return sum;
}

function groups(rows) {
  assert(Array.isArray(rows) && rows.length === 1286);
  const head = [
    ...[0, 14, 29].map(k => ['layout', 0, 0, -1, -1, -1, k]),
    ...[29, 14, 0].map(k => ['warm', 1, 0, -1, -1, -1, k])
  ];
  assert.deepEqual(rows.slice(0, 6), head);
  const offsets = new Map();
  for (let start = 6; start < rows.length; start += 20) {
    const [, index, side, pair, rotation] = rows[start];
    assert([3, 4].includes(index) && [0, 1].includes(side) && [0, 1].includes(pair));
    assert(Number.isInteger(rotation) && rotation >= 0 && rotation < 8);
    const key = [index, side, pair, rotation].join('/');
    assert(!offsets.has(key));
    offsets.set(key, start);
    let count = 0, moment = 0;
    for (let pos = -4; pos < 16; ++pos) {
      const row = rows[start + 4 + pos];
      const kib = row[6];
      assert(pairs[pair].includes(kib));
      assert.deepEqual(row, [pos < 0 ? 'prime' : 'score', index, side, pair,
                             rotation, pos < 0 ? pos : pos % 8, kib]);
      if (pos >= 0 && kib !== 14) {
        ++count;
        moment += pos;
      }
    }
    assert(count === 8 && Math.abs(moment - 60) <= 10);
  }
  assert.equal(offsets.size, 64);
  return (index, side, pair, rotation) => offsets.get([index, side, pair, rotation].join('/'));
}

function paired(rows, start, index, side) {
  const counts = new Map();
  for (let r = 0; r < 8; ++r) {
    const a = start(index, side, 0, r), b = start(index, side, 1, r);
    assert.equal(Math.abs(a - b), 20);
    for (let j = 4; j < 20; ++j) {
      const shared = rows[a + j][6] === 14;
      assert.equal(shared, rows[b + j][6] === 14);
      if (shared) add(counts, b - a);
    }
  }
  assert.equal(counts.get(20), 32);
  assert.equal(counts.get(-20), 32);
}

function layer(arms, start, index, side, pair) {
  const four = new Uint8Array(8 * 16), five = new Uint8Array(4 * 32);
  const physical = new Uint8Array(16 * 2), lag8 = new Uint8Array(12 * 4);
  const moments = [0n, 0n, 0n, 0n];
  const byPosition = [new Map(), new Map()], byHistory = [new Map(), new Map()];
  const delays = [0, 0];
  for (let r = 0; r < 8; ++r) {
    const first = start(index, side, pair, r) + 4;
    for (let j = 0; j < 16; ++j) {
      const i = first + j, bit = Number(arms[i] !== 14);
      let word = 0;
      for (let t = i - 4; t <= i; ++t) word = 2 * word + Number(arms[t] !== 14);
      ++four[(j % 8) * 16 + (word & 15)];
      ++five[(j % 4) * 32 + word];
      ++physical[2 * j + bit];
      if (j >= 4) ++lag8[4 * (j - 4) + 2 * Number(arms[i - 8] !== 14) + bit];
      for (let power = 0; power <= 3; ++power) {
        moments[power] += (bit ? 1n : -1n) * BigInt(i) ** BigInt(power);
      }
      // The eighth lag of the first four scores can cross a group
      // boundary and take a value outside this layer's two arms.
      add(byPosition[bit], [arms[i - 8], j].join('/'));
      add(byHistory[bit], [arms[i - 4], arms[i - 8]].join('/'));
      if (arms[i - 4] === 29 && arms[i - 8] === 14) ++delays[bit];
    }
  }
  assert(four.every(v => v === 1) && five.every(v => v === 1));
  assert(physical.every(v => v === 4) && lag8.every(v => v === 2));
  assert(moments.every(v => v === 0n));
  return {index, side, pair, matched: matches(byPosition), joint: matches(byHistory), delays};
}

function check(rows) {
  const start = groups(rows), arms = rows.map(row => row[6]), layers = [];
  for (const index of [3, 4]) for (const side of [0, 1]) {
    paired(rows, start, index, side);
    for (const pair of [0, 1]) layers.push(layer(arms, start, index, side, pair));
  }
  // Independent total variation formula for the minimum-count matching weight.
  const weights = [];
  for (const {index,side,pair} of layers) {
    const ids = rows.flatMap(([phase,n,d,p],i) =>
      phase==='score' && n===index && d===side && p===pair ? [i] : []);
    assert.equal(ids.length,128);
    for (let b=2; b<=16; ++b) for (let a=1; a<b; ++a) {
      const signed = new Map();
      let count = 0;
      for (const i of ids) if (i>=b) {
        const key = arms[i-a]*32+arms[i-b];
        signed.set(key,(signed.get(key)||0)+(arms[i]===14?1:-1));
        ++count;
      }
      for (const m of signed.values()) count -= Math.abs(m);
      weights.push(count/2);
    }
  }
  let run = 0, longest_run = 0;
  arms.forEach((arm,i) => {
    run = i && arms[i-1]===arm ? run+1 : 1;
    longest_run = Math.max(longest_run,run);
  });
  return {layers,minimum:Math.min(...weights),weight_sum:weights.reduce((x,y)=>x+y,0),
          tests:weights.length,under_32:weights.filter(w=>w<32).length,longest_run};
}

try {
  assert.equal(process.argv.length, 2);
  console.log(JSON.stringify(check(JSON.parse(readFileSync(0, 'utf8')))));
} catch {
  console.error('Invalid bridge schedule.');
  process.exitCode = 1;
}
