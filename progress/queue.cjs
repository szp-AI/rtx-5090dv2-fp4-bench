'use strict';
// node queue.cjs REPO
// Two archived captures. A duration sample is a single device event, even
// on wall-clock rows. Only queue observations are paired by replicate.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');

const modes = ['fp4sp', 'u8mix', 'ffma'];
const counts = [1, 2, 4, 8, 16];
const ops = {fp4sp: 5841155522560, u8mix: 1460288880640, ffma: 45634027520};

function read(root, file, pin) {
  const bytes = readFileSync(join(root, file));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), pin);
  const doc = JSON.parse((file.endsWith('.gz') ? gunzipSync(bytes) : bytes).toString('utf8'));
  assert.equal(doc.mode, 'idle');
  assert.equal(doc.SMs, 170);
  return doc;
}

// Match round(binary64 value * scale), including ties to even.
function ns(value, scale) {
  const x = value * scale, lower = Math.floor(x);
  const n = x-lower === 0.5 && lower % 2 === 0 ? lower : Math.round(x);
  assert(Number.isSafeInteger(n) && n > 0);
  return n;
}

function byRep(rows, size) {
  assert.equal(rows.length, size);
  rows.sort((a,b) => a.rep-b.rep);
  rows.forEach((r,i) => assert.equal(r.rep, i));
  return rows;
}

function equalWeight(values, prev, omit = -1, omit2 = -1) {
  // Include each known predecessor type with weight 1/3. A missing
  // predecessor contributes to neither the sums nor the denominators.
  let top = 0n, bottom = 1n;
  for (const mode of modes) {
    let sum = 0n, count = 0n;
    for (let j = 0; j < values.length; ++j) {
      if (j === omit || j === omit2 || prev[j] !== mode) continue;
      sum += BigInt(values[j]);
      ++count;
    }
    assert(count > 0n);
    top = top * count + sum * bottom;
    bottom *= count;
  }
  bottom *= BigInt(modes.length);
  let a = top, b = bottom;
  while (b) [a,b] = [b,a%b];
  const pair = [Number(top/a), Number(bottom/a)];
  assert(pair.every(Number.isSafeInteger));
  return pair;
}

function report(root) {
  const queue = read(root, 'k780_idle_queue.json',
    'e87bd6e13e5955d17f9eaa920628c3abc6d26bf23792929998f47fb749f9668c');
  const duration = read(root, 'k780_idle_duration.json.gz',
    '5e092f001865228deaa8f989882109b3e856b98a233fdeaeb51abd5a99132637');
  assert.deepEqual(queue.ptx, duration.ptx);
  assert.deepEqual(queue.counts, counts);
  assert.deepEqual(duration.levels, [256, 512, 768, 896, 1024, 2048, 4096]);
  assert.equal(queue.rows.length, 315);
  assert.equal(duration.rows.length, 357);
  // Label predecessors before grouping, including transitions between reps.
  const physical = queue.rows.map((r,i,rows) => {
    assert.equal(r.ops, ops[r.mode]);
    assert.equal(r.rep, Math.floor(i/15));
    return {rep:r.rep, mode:r.mode, count:r.count, prev:i ? rows[i-1].mode : null,
            event:ns(r.event_ms, 1e6), wall:ns(r.wall_s, 1e9)};
  });
  for (const r of duration.rows) {
    assert.equal(r.blocks, 170);
    assert.equal(BigInt(r.ops_block) * 170n * 4096n, BigInt(ops[r.mode]) * BigInt(r.level));
  }
  const out = [];
  for (const mode of modes) {
    const byCount = new Map(), singles = new Map();
    for (const count of counts) {
      const shots = physical.filter(r => r.mode === mode && r.count === count);
      const short = duration.rows.filter(r => r.mode === mode && r.level * count === 4096);
      byCount.set(count, byRep(shots, 21));
      singles.set(count, byRep(short, 17).map(r => ns(r.ms, 1e6)));
    }
    for (const clock of ['event', 'wall']) for (const count of counts) {
      const shots = byCount.get(count), base = byCount.get(1);
      const prev = shots.map(r => r.prev), values = shots.map(r => r[clock]);
      const paired = [];
      for (const r of shots) {
        const ref = base[r.rep];
        if (r.prev !== null && r.prev === ref.prev) paired.push(r[clock] - ref[clock]);
      }
      out.push({mode, clock, count, ns:values, prev, solo:singles.get(count),
                equal:equalWeight(values, prev),
                omit:values.map((_,i) => equalWeight(values, prev, i)), paired});
    }
  }
  // Fixed FP4 comparisons. Repeat the full comparison after withholding
  // both observations for every pair of rounds, retaining all other rows.
  const compare = ([a,b],[c,d]) => BigInt(a)*BigInt(d) - BigInt(c)*BigInt(b);
  const total = v => v.reduce((a,b)=>a+b,0);
  for (const clock of ['event','wall']) {
    const pool=out.filter(r=>r.clock===clock&&r.mode==='fp4sp');
    const raw=pool.reduce((a,b)=>total(a.ns)<total(b.ns)?a:b);
    const equal=pool.reduce((a,b)=>compare(a.equal,b.equal)<0n?a:b);
    assert.equal(raw.count,clock==='event'?4:2);
    assert.equal(equal.count,4);
    const omitted=(r,i,j)=>equalWeight(r.ns,r.prev,i,j);
    let reversals=0;
    for(let i=0;i<20;++i) for(let j=i+1;j<21;++j) {
      const reversal=compare(omitted(pool[2],i,j),omitted(pool[0],i,j))>0n;
      if(reversal) ++reversals;
      if(i===19)assert(reversal);
    }
    assert.equal(reversals,clock==='event'?5:13);
    const best=pool[0].ns.map((_,i)=>Math.min(...pool.map(x=>x.ns[i])));
    assert(best.every(t=>BigInt(t)*3352000n>BigInt(ops.fp4sp)));
    assert.equal(Math.round(ops.fp4sp*21/total(best)/10),clock==='event'?247737:245560);
  }
  return out;
}

if (process.argv.length !== 3) throw Error('usage: node queue.cjs REPO');
console.log(JSON.stringify(report(process.argv[2])));
