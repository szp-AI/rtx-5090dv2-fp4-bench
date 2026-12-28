'use strict';

// Reconstruct the eight public R38 windows. No CUDA or device libraries.
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const HASH = '4be909d194e8c07589c64707f77a51b2749807b37d3908bddaf28c6d36768a57';
const BATCH = 16;
const PLAN = [
  ['fp4', 621429, 1, 245], ['fp4', 621429, 8, 245],
  ['fp4', 905579, 8, 245], ['fp4', 905579, 1, 244],
  ['int8', 621429, 1, 245], ['int8', 621429, 2, 245],
  ['int8', 905579, 2, 246], ['int8', 905579, 1, 245]
];
// 1,360 warps, 128 segments, 64 repetitions and two 4-by-4 MMA arrays.
const MMA = 1360 * 128 * 64 * 2 * 16;
const ops = {fp4: MMA*16*8*128*2, int8: MMA*16*8*32*2};
const int = Number.isSafeInteger;
const sum = values => values.reduce((s, x) => s+x, 0);
const mean = values => sum(values)/values.length;

function need(ok, message) {
  if (!ok) throw new Error(message);
}

function meter(v) {
  need(Array.isArray(v) && v.length === 6 && v.every(Number.isFinite)
       && v[0] > 0 && v[1] > 0 && v[2] < 63 && int(v[4]) && !(v[4] & 232)
       && v[5] === 400, 'telemetry');
}

function measure(window, ns, n) {
  const {wall_ns, energy_mJ, batches} = window;
  need(int(wall_ns) && ns <= wall_ns && wall_ns < ns+1e9
       && Array.isArray(batches) && batches.length === n, 'window extent');
  need(ns === 1.5e9 ? energy_mJ === null : int(energy_mJ) && energy_mJ > 0, 'energy');
  meter(window.after);
  const event = [], complete = [], gaps = [];
  let previous = 0, batch_ns = 0;
  for (const [i, b] of batches.entries()) {
    need(Array.isArray(b) && b.length === 5, 'batch layout');
    const [start, stop, elapsed, pre, counts] = b;
    need([start, stop, elapsed].every(int) && previous <= start && start-previous < 5e8
         && start < stop && stop <= wall_ns && stop-start < 6e8
         && 0 < elapsed && elapsed <= stop-start, 'batch timing');
    need(previous < ns, 'continued past first feasible stop');
    meter(pre);
    need(Array.isArray(counts) && counts.length === 5 && counts[0] === BATCH
         && counts.slice(1).every(x => x === 0), 'placement');
    if (i > 0 && start-previous > 1600000) gaps.push(i);
    complete.push(stop-previous);
    event.push(elapsed);
    batch_ns += stop-start;
    previous = stop;
  }
  need(previous >= ns && sum(complete) === previous && sum(event) <= batch_ns
       && batch_ns <= wall_ns, 'measurement bounds');
  return {event, complete, gaps, batch_ns};
}

function totals(rows) {
  const out = {};
  for (const key of ['wall_ns', 'batch_ns', 'event_ns', 'n']) {
    out[key] = sum(rows.map(row => row[key]));
    need(int(out[key]), 'unsafe total');
  }
  out.work = rows.reduce((work, row) => work+BigInt(row.work), 0n).toString();
  return out;
}

function lagOne(windows, key) {
  const x = [], y = [];
  // Center the whole series in each window before taking adjacent pairs.
  for (const window of windows) {
    const values = window[key], m = mean(values);
    for (let j = 1; j < values.length; j++) {
      x.push(values[j-1]-m);
      y.push(values[j]-m);
    }
  }
  // Removing the two endpoints leaves small, unequal marginal means.
  const mx = mean(x), my = mean(y);
  let xx = 0, xy = 0, yy = 0;
  for (let i = 0; i < x.length; i++) {
    const u = x[i]-mx, v = y[i]-my;
    xx += u*u;
    xy += u*v;
    yy += v*v;
  }
  need(xx > 0 && yy > 0, 'constant series');
  return xy/Math.sqrt(xx*yy);
}

function jointStats(windows) {
  let gap_count = 0, gap3 = 0, gap_pairs = 0;
  for (const {gaps} of windows) {
    gap_count += gaps.length;
    for (let i = 1; i < gaps.length; i++) {
      gap_pairs++;
      if (gaps[i]-gaps[i-1] === 3) gap3++;
    }
  }
  return {event_r: lagOne(windows, 'event'), complete_r: lagOne(windows, 'complete'),
          gap_count, gap3, gap_pairs};
}

function replay(doc) {
  need(doc.complete === true && doc.scored === false && doc.seen === true
       && doc.groups === BATCH && doc.alloc === 82944 && doc.rows.length === PLAN.length
       && int(doc.elapsed_ns), 'holdout header');
  const windows = [], arms = new Map(), refs = new Map(), traces = {fp4: [], int8: []};
  let last = 0;
  for (const [i, row] of doc.rows.entries()) {
    const [kind, seed, p, n] = PLAN[i];
    need(row.kind === kind && row.seed === seed && row.requested === p
         && row.ops === ops[kind], 'ABBA schedule or work');
    need(row.precheck === true && row.guards === true && row.faults === 2
         && JSON.stringify(row.initial) === '[1,0,0,0,0]', 'precheck');
    need(int(row.start_ns) && int(row.end_ns) && last <= row.start_ns
         && row.start_ns < row.end_ns && row.end_ns <= doc.elapsed_ns
         && row.warm.wall_ns + row.timed.wall_ns <= row.end_ns-row.start_ns, 'window order');
    last = row.end_ns;
    const label = kind+'/'+seed;
    if (refs.has(label)) need(refs.get(label) === JSON.stringify(row.reference), 'paired input');
    refs.set(label, JSON.stringify(row.reference));
    measure(row.warm, 1.5e9, 18);
    const trace = measure(row.timed, 21e9, n);
    traces[kind].push(trace);
    const item = {wall_ns: row.timed.wall_ns, batch_ns: trace.batch_ns,
                  event_ns: sum(trace.event), work: (BigInt(row.ops)*BigInt(BATCH*n)).toString(), n};
    windows.push(item);
    const key = kind+'/'+p;
    if (!arms.has(key)) arms.set(key, []);
    arms.get(key).push(item);
  }
  need(new Set(doc.rows.map(row => row.reference.gold)).size === 4, 'reference count');
  const groups = Object.fromEntries([...arms].map(([key, rows]) => [key, totals(rows)]));
  const joint = ['fp4', 'int8'].map(kind => jointStats(traces[kind]));
  return {windows, groups, joint, total: totals(windows)};
}

need(process.argv.length === 3, 'usage: node envelope.cjs ROOT');
const raw = readFileSync(join(process.argv[2], 'DV2-Frontier', 'holdout01.json.gz'));
need(createHash('sha256').update(raw).digest('hex') === HASH, 'R38 holdout checksum');
const doc = JSON.parse(gunzipSync(raw).toString('utf8'));
process.stdout.write(JSON.stringify(replay(doc))+'\n');
