// node independent.cjs ROOT [python.json]
// Closed input set: eight public G1 files. No device calls. Counter passes
// check the raw instruction totals separately from the screen timings.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { gunzipSync } = require('node:zlib');
const { isDeepStrictEqual: same } = require('node:util');
const tags = ['q0', 'q5', 'q16'];
const pins = {
  q0: '65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30',
  q5: 'ab3c7f1bf9ccde0b242875e7610d7ac4b70df38849aee77a12885e780af1c2fa',
  q16: 'dd7f9f71855a8af4c4a69d1bffc93e1f59c3b04757cafd5e6875e573bfa25f2f',
};
const longPins = [
  ['abed41127b8bac0bc4e5d34d379a083bb4729dcb7037329de2f4cfd13cd8ec19',
   'ea603c8282397ff0ad3b51aa2675427560ad45c59bb87d78968a3c7ecd1841fb',
   '614f9651678a77d883dadf606aa4b23fba4ec805dc162b32c6e898f61f8ce4f2'],
  ['7ca02dc749d14ff48fe9dbde26c0cc1ff9995b4fcc50c15ce223930fbb01bb2e',
   '7f4b82a816209427253c86ce59f381dd4999b4a7d67eaa12d799632f83197450',
   'b16fbf9270efb33f231a076032aa9745ace4c90914889167a349160b2436675f'],
];
const SHA = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const SM = 170n, N = 32768, WORDS = 510 * 128 * 64;
function need(ok, message) { if (!ok) throw new Error(message); }
function int(x) {
  need(Number.isSafeInteger(x) && x >= 0, 'unsigned integer');
  return BigInt(x);
}
function read(relative, pin) {
  const b = fs.readFileSync(path.join(process.argv[2], 'r38/g1', relative));
  need(SHA(b) === pin, 'changed public file ' + relative);
  return JSON.parse(gunzipSync(b));
}
function counts(tag, n = N) {
  const k = BigInt(tag.slice(1));
  const warps = 510n * 4n * 2n * int(n);
  const omma = warps * (16n-k), qmma = warps * 2n*k;
  const norm = omma + qmma/2n;
  const ops = (128n*omma + 64n*qmma) * 16n*8n*2n;
  need(ops === int(WORDS)*2n*128n*2n*int(n), 'matrix volume');
  return { omma, qmma, raw: omma + qmma, norm, ops };
}
function work(d, tag, n = N) {
  const c = counts(tag, n);
  need(d.words === WORDS && int(d.omma) === c.omma && int(d.qmma) === c.qmma &&
       int(d.ops) === c.ops, 'work ' + tag);
}
function images(q, w) {
  need(q.completed === true && q.layout_pass === true && int(q.device.sm) === SM &&
       w.complete === true, 'source status');
  for (const tag of tags) {
    const a = q.images[tag], b = w.images[tag], l = b.layout, k = +tag.slice(1);
    for (const image of [a, b]) {
      need(image.cubin_sha256 === pins[tag] && image.nt === 128 &&
           image.resident_ctas === 3 && image.stack === 0 && image.loads === 0 && image.stores === 0 &&
           (image.sites.OMMA || 0) === 17*(16-k) && (image.sites.QMMA || 0) === 34*k, 'image ' + tag);
    }
    need(a.text_sha256 === b.text_sha256 && l.grid === 510 && l.nt === 128 && l.tag === tag &&
         l.rounds === N && w.loaded[tag] === 3, 'wave layout');
    work(l, tag);
  }
}
function block(tag, count, wall, event) {
  need(tags.includes(tag) && [1, 4].includes(count) && wall > 0n && event > 0n, 'batch');
  return {tag, count: int(count), wall, event};
}
function joint(q) {
  const p = q.plan;
  need(p.orders.length === 12 && p.bindings.length === 14 && q.checks.length === 45 &&
       q.rows.length === 72 && new Set(p.bindings.map(b => b.output)).size === 14, 'joint inventory');
  for (const {binding_sha256, ...b} of [p.layout, ...p.bindings]) {
    need(same(b.grid, [510,1,1]) && b.threads === 128 &&
         SHA(JSON.stringify(b, Object.keys(b).sort())) === binding_sha256, 'input binding');
  }
  function checked(r, phase, j, side, tag) {
    const b = j === null ? p.layout : p.bindings[j];
    need(same([r.phase, r.j, r.side, r.tag], [phase, j, side, tag]) && r.cubin === pins[tag] &&
         r.launches === 1 && r.n === b.rounds && r.n === (j === null ? 1 : N) &&
         same(r.inputs, b.inputs) && r.binding_sha256 === b.binding_sha256 &&
         r.expected === b.output && same(r.got, [b.output]) && r.words === WORDS &&
         r.errors === 0 && r.ok === true && r.canaries === true, 'joint readback');
    work(r.work, tag, r.n);
  }
  const seen = new Set();
  for (const r of q.checks) {
    need(tags.includes(r.tag) && (r.j === null || (Number.isInteger(r.j) && r.j >= 0 && r.j < 14)),
         'control');
    checked(r, r.j === null ? 'layout' : r.j < 12 ? 'full' : 'steady_input', r.j, null, r.tag);
    seen.add(r.j + '/' + r.tag);
  }
  need(seen.size === 45, 'control coverage');
  const rows = [];
  let previous = 0n;
  for (const [j, orders] of p.orders.entries()) {
    need(orders.length === 2 && same([...orders[0]].sort(), [...tags].sort()) &&
         same([...orders[1]].reverse(), orders[0]), 'joint balance');
    for (const [side, order] of orders.entries()) for (const tag of order) {
      const r = q.rows[rows.length];
      checked(r, 'joint', j, side, tag);
      need(int(r.begin_ns) >= previous && int(r.end_ns)-int(r.begin_ns) === int(r.wall_ns), 'joint clock');
      previous = int(r.end_ns);
      rows.push(block(tag, 1, int(r.wall_ns), int(r.event_ns)));
    }
  }
  return rows;
}
function wave(w) {
  const kept = w.rows.filter(r => tags.includes(r.tag));
  need(kept.length === 27 && w.plan.length === 2 && w.inputs['10'].output !== w.inputs['20'].output,
       'wave inventory');
  for (const r of kept) {
    const b = w.inputs[r.key];
    need(r.errors === 0 && r.canaries === true && r.words === WORDS*r.count &&
         b.words === WORDS && b.rounds === (r.phase === 'layout' ? 1 : N) && b.inputs.length === 2 &&
         [...b.inputs, b.output].every(x => /^[0-9a-f]{64}$/.test(x)), 'wave readback');
  }
  const layout = kept.filter(r => r.phase === 'layout');
  need(same(layout.map(r => r.tag).sort(), [...tags].sort()) &&
       layout.every(r => r.key === '00' && r.count === 1), 'wave layout control');
  for (const kind of ['tensor', 'occupancy']) {
    const c = w.ranges[kind], passes = w.rows.filter(r => r.phase === kind);
    need(c.manual === true && c.dropped === 0 && c.passes === 1 &&
         [passes, c.planned, c.raw, c.ms].every(a => a.length === 34), 'profile records');
    const index = c.metrics.indexOf('sm__inst_executed_pipe_tensor.sum');
    if (kind === 'tensor') need(index >= 0, 'tensor field');
    const seen = new Set();
    for (const [i, r] of passes.entries()) {
      if (!tags.includes(r.tag)) continue;
      const {name, counters} = c.raw[i];
      need(name === c.planned[i] && name === 'x'+String(i).padStart(2, '0')+'_'+r.tag+'_510_4' &&
           r.side === +(i >= 17) && r.key === (r.side ? '20' : '10') && r.count === 1 &&
           Math.round(c.ms[i]*1e6) === r.wall_ns && counters.length === c.metrics.length &&
           counters.every(v => Number.isFinite(v) && v > 0), 'profile binding');
      if (kind === 'tensor') need(int(counters[index]) === counts(r.tag).raw, 'raw instructions');
      seen.add(r.side + r.tag);
    }
    need(seen.size === 6, 'counter pairs');
  }
  // Per-run keys reference wave input receipts. This file records canaries,
  // word counts and errors, without per-shot output hashes or separate events.
  const screen = kept.filter(r => r.phase === 'screen'), rows = [];
  for (const [i, pair] of w.plan.entries()) {
    need(pair.length === 2 && same([...pair[0]].reverse(), pair[1]), 'wave balance');
    for (const [side, order] of pair.entries()) {
      const seq = order.filter(t => tags.includes(t));
      need(same([...seq].sort(), [...tags].sort()), 'wave tags');
      for (const tag of seq) {
        const r = screen[rows.length];
        need(r.key === (i ? '20' : '10') && r.tag === tag && r.side === side && r.count === 4,
             'screen pairing');
        rows.push(block(tag, 4, int(r.wall_ns), int(r.event_ns)));
      }
    }
  }
  return rows;
}
function long(q) {
  const rows = [];
  let previous = 0n;
  for (const [side, order] of q.plan.steady.entries()) {
    need(same([...order].sort(), [...tags].sort()), 'long order');
    for (const tag of order) {
      const d = read('r36/raw/long_'+side+'_'+tag+'.json.gz', longPins[side][tags.indexOf(tag)]);
      const b = q.plan.bindings[12+side], r = d.readback, m = d.meter;
      const n = d.blocks.length*4, warm = d.warm_batches;
      need(d.status === 'complete' && d.tag === tag && d.side === side && d.j === 12+side &&
           d.n === N && d.cubin === pins[tag] && d.binding_sha256 === b.binding_sha256 &&
           d.batch === 4 && warm === ({q0:12, q5:10, q16:5})[tag] && d.launches === n-4*warm &&
           d.launches <= d.timed_slots && 4*warm <= d.warm_slots, 'long pairing');
      work(d.work, tag);
      need(r.expected === b.output && r.ok === true && r.errors.length === n &&
           r.errors.every(e => e === 0) && r.canary_pairs === n && r.words === WORDS*n, 'long readback');
      need(m.hz === 1 && m.calls === 2 && m.call_ns.length === 2 && m.call_ns.every(v => v > 0) &&
           m.mJ.length === 2 && m.mJ[0] === 0 && m.mJ[1] > 0 && m.samples.length === 22 &&
           m.samples.every((s,i) => s.k === i && s.limit === 400 && s.clock > 0) &&
           d.begin_ns <= m.a && m.a < m.b && m.b <= d.end_ns, 'meter');
      let wall = 0n, event = 0n;
      for (const [i, tuple] of d.blocks.entries()) {
        const [a, end, ev] = tuple.map(int);
        need(tuple.length === 3 && previous <= a && a < end && ev > 0n, 'long chronology');
        previous = end;
        if (i < warm) continue;
        // Retain inter-batch time within this window only.
        const stop = i+1 < d.blocks.length ? int(d.blocks[i+1][0]) : end;
        rows.push(block(tag, 4, stop-a, ev));
        wall += stop-a;
        event += ev;
      }
      need(d.begin_ns === d.blocks[warm][0] && int(d.end_ns) === previous &&
           wall === int(d.wall_ns) && wall === previous-int(d.begin_ns) &&
           event === int(d.event_ns), 'long clocks');
    }
  }
  return rows;
}

// Keep all cross-products, differences and threshold comparisons exact.
const ratio = (a,b) => Number(a)/Number(b);
function advantage({q0:[a,x], q5:[b,y], q16:[c,z]}) {
  const serial = y*(11n*a*z+5n*c*x);
  return ratio(100n*(serial-16n*b*x*z), serial);
}
function summary(rows, clock) {
  const result = {}, pooled = {}, extreme = {};
  for (const tag of tags) {
    const part = rows.filter(r => r.tag === tag);
    const {raw, norm, ops} = counts(tag);
    let elapsed = 0n, shots = 0n, rawHits = 0, normHits = 0;
    for (const r of part) {
      const t = r[clock], k = r.count;
      if (1000n*raw*k > 415n*SM*t) rawHits++;
      if (1000n*norm*k > 415n*SM*t) normHits++;
      elapsed += t;
      shots += k;
      const prev = extreme[tag];
      if (!prev || (tag === 'q5' ? t*prev[1] > prev[0]*k : t*prev[1] < prev[0]*k))
        extreme[tag] = [t,k];
    }
    pooled[tag] = [elapsed, shots];
    need(shots > 0n && Number.isSafeInteger(Number(elapsed)), 'aggregate range');
    result[tag] = {blocks: part.length, launches:Number(shots), ns:Number(elapsed),
      raw_gt_415:rawHits, norm_gt_415:normHits, raw_rate:ratio(raw*shots,SM*elapsed),
      norm_rate:ratio(norm*shots,SM*elapsed), tops:ratio(ops*shots,1000n*elapsed)};
  }
  result.serial_saved_pct = advantage(pooled);
  result.fast_pure_margin_pct = advantage(extreme);
  return result;
}
// Resolve every wave receipt before selecting the five mixtures. Use the
// original input key (including the pack size), not just its first digit.
const mixtures = {
  q5:['q0','q16',5], M16b4:['O16','Q16',4], M8w4:['O8r','Q8',4],
  M8w8:['O8r','Q8',2], M4b8:['O4','Q4',2],
};
function series(w) {
  const names = Object.keys(w.images);
  const norm = counts('q0').norm, ops = counts('q0').ops;
  need(names.length === 17 && w.rows.length === 153 && w.seeds.length === 8 &&
       new Set(w.seeds).size === 8, 'full wave inventory');
  const byTag = {}, shapes = {};
  for (const tag of names) {
    const img = w.images[tag], d = img.layout, o = int(d.omma), h = int(d.qmma);
    need(d.tag === tag && img.nt === d.nt && w.loaded[tag] === img.resident_ctas &&
         int(d.ops) === ops && 2n*o+h === 2n*norm &&
         d.words*d.rounds === WORDS*N && [WORDS, 4*WORDS].includes(d.words), 'layout '+tag);
    if (d.tiles) {
      const [r,c] = d.tiles;
      need(d.grid*(d.nt/32)*r*c*128 === d.words && d.grid === 2040*d.parts, 'tiling '+tag);
    }
    shapes[tag] = {o,h, pack:d.words === WORDS ? 0 : 1};
    byTag[tag] = [];
  }
  for (const [tag,[base,half,k]] of Object.entries(mixtures)) {
    const a = shapes[tag], b = shapes[base], c = shapes[half];
    need(b.o === norm && c.h === 2n*norm && a.h*8n === norm*int(k) &&
         b.pack === a.pack && a.pack === c.pack, 'mix fraction '+tag);
  }
  for (const pack of [0,1]) for (const set of [0,1,2]) {
    const item = w.inputs[String(set)+pack], width = pack ? 4 : 1;
    const seeds = set ? w.seeds.slice(4*(set-1),4*(set-1)+width) : [];
    need(item.words === width*WORDS && item.rounds === (set ? N/width : 1) &&
         same(seeds,item.seeds) && item.inputs.length === 2 &&
         [...item.inputs,item.output].every(s => /^[a-f0-9]{64}$/.test(s)), 'wave inputs');
  }
  const sources = {screen:[], occupancy:[], tensor:[]};
  for (const phase of ['layout', ...Object.keys(sources)]) {
    const profile = phase === 'occupancy' || phase === 'tensor';
    const capture = w.ranges[phase];
    const order = phase === 'layout' ? [names] : profile ? [names, [...names].reverse()] : w.plan.flat();
    const rows = w.rows.filter(r => r.phase === phase);
    need(rows.length === order.length*names.length, 'phase size');
    for (const [turn,seq] of order.entries()) {
      need(same([...seq].sort(), [...names].sort()), 'phase permutation');
      const set = profile ? turn+1 : phase === 'layout' ? 0 : 1+(turn>>1);
      const side = phase === 'layout' ? null : turn%2;
      const paired = {};
      for (const [j,tag] of seq.entries()) {
        const index = turn*names.length+j;
        const r = rows[index], d = w.images[tag].layout;
        need(r.tag === tag && r.side === side && r.key === String(set)+shapes[tag].pack &&
             r.count === (phase === 'screen' ? 4 : 1) && r.words === r.count*d.words &&
             r.errors === 0 && r.canaries === true && int(r.wall_ns)>0n && int(r.event_ns)>0n,
             'row binding '+phase+' '+tag);
        paired[tag] = r;
        if (!profile) continue;
        const {name,counters} = capture.raw[index];
        const binding = ['x'+String(index).padStart(2,'0'), tag, d.grid, d.nt/32].join('_');
        need(name === binding && name === capture.planned[index] &&
             Math.round(capture.ms[index]*1e6) === r.wall_ns &&
             counters.length === capture.metrics.length && counters.every(v => Number.isFinite(v) && v>0),
             'counter record '+tag);
        if (phase === 'tensor') {
          const metric = 'sm__inst_executed_pipe_tensor.sum';
          need(capture.metrics.filter(x => x === metric).length === 1, 'tensor counter');
          const value = int(counters[capture.metrics.indexOf(metric)]);
          need(value === shapes[tag].o+shapes[tag].h, 'instruction count '+tag);
          // Numerator and both times must come from this same single launch.
          byTag[tag].push({wall:ratio(value,SM*int(r.wall_ns)), event:ratio(value,SM*int(r.event_ns))});
        }
      }
      if (phase !== 'layout') sources[phase].push(paired);
    }
  }
  const counted = names.map(tag => ({tag,samples:byTag[tag]}));
  need(counted.every(r => r.samples.length === 2), 'tensor pair count');
  const mixed = {};
  for (const [phase, rows] of Object.entries(sources)) {
    mixed[phase] = {};
    for (const clock of ['wall','event']) mixed[phase][clock] = mix(rows, shapes, clock, norm, ops);
  }
  return {counted,mixed};
}

function mix(rows, shapes, clock, norm, ops) {
  // A four-launch event divided by four can have a fractional ns. Keep
  // all per-launch durations in quarter-ns through the final division.
  const time = r => int(r[clock+'_ns'])*(4n/int(r.count));
  const out = {};
  for (const [tag,[base,half]] of Object.entries(mixtures)) {
    const {o,h} = shapes[tag];
    let shorter = 0, sumBase = 0n, sumMixed = 0n, sumSerial = 0n;
    for (const pair of rows) {
      const x = pair[tag], b = pair[base], c = pair[half];
      need(b.key === x.key && x.key === c.key && b.side === x.side && x.side === c.side,
           'matched input and side');
      // Weight by actual K128 work and K64 work, not raw instruction share.
      const serial = o*time(b) + h/2n*time(c);
      if (time(x)*norm < serial) shorter++;
      sumBase += time(b);
      sumMixed += time(x);
      sumSerial += serial;
    }
    const factor = 4n*int(rows.length);
    out[tag] = {controls:[base,half], pairs:rows.length, shorter,
      time_vs_serial_pct:ratio(100n*(sumMixed*norm-sumSerial),sumSerial),
      speed_vs_k128_pct:ratio(100n*(sumBase-sumMixed),sumMixed),
      raw_rate:ratio((o+h)*factor, SM*sumMixed), norm_rate:ratio(norm*factor, SM*sumMixed),
      tops:ratio(ops*factor,1000n*sumMixed)};
  }
  // Enumerate the full Cartesian product to bound the second difference
  // even after breaking all pairings. Separately retain the observed pairs.
  const curve = (a,b,c) => time(a.O8r)-2n*time(b.M8w8)+time(c.M8w4);
  const ms = x => ratio(x,4000000n);
  let minimum = curve(rows[0], rows[0], rows[0]);
  for (const a of rows) for (const b of rows) for (const c of rows) {
    const x = curve(a,b,c);
    if (x < minimum) minimum = x;
  }
  out.curvature_ms = {paired:rows.map(r => ms(curve(r,r,r))), conservative_min:ms(minimum)};
  return out;
}
function verify(a,b,k = 'report') {
  if (typeof a === 'number') {
    need(Number.isFinite(b) && Math.abs(a-b) <= 1e-8, 'disagreement ' + k);
    return;
  }
  if (a === null || typeof a !== 'object') {
    need(a === b, 'value ' + k);
    return;
  }
  need(b && Array.isArray(a) === Array.isArray(b) &&
       same(Object.keys(a).sort(), Object.keys(b).sort()), 'keys ' + k);
  for (const key of Object.keys(a)) verify(a[key], b[key], k+'.'+key);
}
function main() {
  need([3,4].includes(process.argv.length), 'usage: node independent.cjs ROOT [python.json]');
  const q = read('r36/raw/q.json.gz', '4381c73e56b81deb160fb9591846a7c8080ba0fc13d9b528052fab862c1e995d');
  const w = read('wave01/waves.json.gz', 'd815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c');
  images(q,w);
  const result = {};
  for (const [key,rows] of Object.entries({joint:joint(q), wave:wave(w), long:long(q)}))
    result[key] = {wall:summary(rows,'wall'), event:summary(rows,'event')};
  const report = {summary:result,...series(w),qualification:null};
  if (process.argv[3]) verify(report, JSON.parse(fs.readFileSync(process.argv[3], 'utf8').replace(/^\uFEFF/, '')));
  console.log(JSON.stringify(report,null,2));
}
main();
