'use strict';

// node timing.cjs RELEASE
// Independent, offline arithmetic on two pinned public captures. No runner
// is executed. Host minus event mixes clocks and includes unlabelled work.
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { createHash } = require('node:crypto');
const { gunzipSync } = require('node:zlib');

if (process.argv.length !== 3) throw Error('usage: node timing.cjs RELEASE');
const root = process.argv[2];
function check(ok) {
  if (!ok) throw Error('inconsistent public timing capture');
}
function read(name, digest) {
  const bytes = readFileSync(join(root, name));
  check(createHash('sha256').update(bytes).digest('hex') === digest);
  if (!name.endsWith('.py')) {
    return JSON.parse((name.endsWith('.gz') ? gunzipSync(bytes) : bytes).toString('utf8'));
  }
}
const sum = a => a.reduce((s, x) => s + x, 0);
const mapKeys = (keys, f) => Object.fromEntries(keys.map(k => [k, f(k)]));
const combine = rows => mapKeys(Object.keys(rows[0]), k => sum(rows.map(r => r[k])));
const difference = (a, b) => mapKeys(Object.keys(a), k => a[k] - b[k]);

// The q0 and Or4 captures are matched by side and batch index. Host gaps
// inside each sliding window count towards wall time. Windows overlap.
function series(d) {
  const b = d.blocks.slice(d.warm_batches);
  const prefix = [0];
  let gaps = 0;
  b.forEach(([start, end, event], i) => {
    prefix.push(prefix[i] + event);
    if (i) gaps += start - b[i - 1][1];
  });
  const wall = b.at(-1)[1] - b[0][0];
  const events = prefix.at(-1);
  check(events === d.event_ns && wall === d.wall_ns && wall >= 21e9);
  check(b[0][0] === d.begin_ns && b.at(-1)[1] === d.end_ns);
  const sums = {
    launches: b.length * 4, event_ns: events, batch_host_ns: wall - gaps,
    host_minus_event_ns: wall - gaps - events, gaps_ns: gaps, wall_ns: wall,
  };
  const spans = (clock, n) => Array.from({length: b.length + 1 - n}, (_, i) =>
    clock === 'event' ? prefix[i + n] - prefix[i] : b[i + n - 1][1] - b[i][0]);
  return {sums, spans};
}

function aligned(q, o) {
  const less = ([a, b], [c, d]) => BigInt(a) * BigInt(d) < BigInt(c) * BigInt(b);
  // The inputs are positive, so divide before subtracting the unit gain.
  const ppm = ([a, b]) => Number(1000000n * BigInt(a) / BigInt(b)) - 1000000;
  return mapKeys(['event', 'wall'], clock => mapKeys([1, 32], n => {
    const a = q.spans(clock, n), b = o.spans(clock, n);
    check(a.length === b.length && a.length === 173 - n);
    let min = [a[0], b[0]], max = min, wins = 0, ties = 0;
    for (let i = 0; i < a.length; ++i) {
      const pair = [a[i], b[i]];
      if (less(pair, min)) min = pair;
      if (less(max, pair)) max = pair;
      wins += a[i] > b[i];
      ties += a[i] === b[i];
    }
    return {windows: a.length, or4_faster: wins, tied: ties,
      min_q0_over_or4_ns: min, max_q0_over_or4_ns: max,
      min_gain_ppm_floor: ppm(min), max_gain_ppm_floor: ppm(max)};
  }));
}

// Preserve the sample mean as the exact ratio sum_MHz / n.
function clocks(ds, trim) {
  return mapKeys(['q0', 'or4'], arm => {
    const points = ds.filter(d => (arm === 'q0') === (d.tag === 'q0'))
      .flatMap(d => d.meter.samples.slice(trim, -trim).map(x => x.clock));
    return {n: points.length, sum_MHz: sum(points),
      min_MHz: Math.min(...points), max_MHz: Math.max(...points)};
  });
}

function or4() {
  const folder = 'r38/g1/r36/or4/';
  const runner = '4b2943c1eaebe9557634d2f58f8bb25d838f92d371092192dae176480434fc65';
  read('r38/g1/or4_run.py', runner);
  const watch = read('r38/g1/r36/or4.watch.json', 'd0606cc38143e05596c846ad0cf649fdb34193b2f444be2a5d36334b0c6f7375');
  check(watch.completed && watch.fault === null && watch.sources['or4_run.py'] === runner);
  const end = read(folder + 'end.json.gz', '32384cbd0b6f93391f5ac76531bbd386afe65ff42c7b99604923c5e3ea1b3c9c');
  const q = read(folder + 'q.json.gz', 'c162a2abb39a79450283a17f6de7691c4c1b9d3f483bc363c7de9da5b2e257a1');
  check(end.all_done && end.status === 'complete' && Number.isSafeInteger(end.finish));
  check(q.completed && q.layout_pass && q.plan.bindings.length === 14);
  const order = [
    [0, 'q0', 'b0ebec1e48f518ef794b3e9cb09ab1f352039b13d61130768015628f29c55b34'],
    [0, 'Or4x1s0O1', 'c06d89558e81fdb78cc2188b4118e1be496a7ce9861d4128cd7506b45e9851a2'],
    [1, 'Or4x1s0O1', '8056f2f83bfbfd0a188acfa0b337e6d93dbf3121ceaf22430917f2dfa6d7e660'],
    [1, 'q0', '48ade0f5751585138db84f7ea12103854eefde953016ad917ec7e3ba2fd12993'],
  ];
  const words = 510 * 8192, ops = words * 256 * 65536;
  const ds = order.map(([side, tag, hash]) => {
    const d = read(folder + 'long_' + side + '_' + tag + '.json.gz', hash);
    const input = q.plan.bindings[12 + side];
    check(d.status === 'complete' && d.side === side && d.tag === tag && d.n === 32768);
    check(d.binding_sha256 === input.binding_sha256 && d.cubin === q.images[tag].cubin_sha256);
    check(d.batch === 4 && d.warm_batches === 12 && d.blocks.length === 184 && d.launches === 688);
    check(d.work.ops === ops && d.work.words === words && d.work.omma === ops / 32768 && !d.work.qmma);
    const r = d.readback;
    check(r.ok && r.expected === input.output && r.words === 736 * words && r.canary_pairs === 736);
    check(r.errors.length === 736 && r.errors.every(x => x === 0));
    d.blocks.forEach((row, i) => {
      const [lo, hi, t] = row;
      check(row.length === 3 && row.every(Number.isSafeInteger) && lo < hi && t > 0);
      check(!i || d.blocks[i - 1][1] <= lo);
    });
    check(d.meter.samples.length === 22 && d.meter.samples.every((s, i) =>
      s.k === i && Number.isSafeInteger(s.clock) && s.clock > 0 &&
      (i === 0 || i === 21 || (s.at_ns > d.begin_ns && s.at_ns < d.end_ns))));
    return d;
  });
  const pairs = [0, 1].map(side => {
    const two = ds.filter(d => d.side === side);
    const a = series(two.find(d => d.tag === 'q0'));
    const b = series(two.find(d => d.tag !== 'q0'));
    return {q0: a.sums, or4: b.sums, clocks_trim1: clocks(two, 1), aligned: aligned(a, b)};
  });
  const totals = mapKeys(['q0', 'or4'], k => combine(pairs.map(p => p[k])));
  const delta = difference(totals.q0, totals.or4);
  check(delta.wall_ns === delta.event_ns + delta.host_minus_event_ns + delta.gaps_ns);
  // The saved finish is not an arm-specific timestamp. Treat every interval
  // outside the recorded batches as a whole, including verification and switches.
  const span = end.finish - ds[0].blocks[0][0];
  const tails = ds.map((d, i) => (i === 3 ? end.finish : ds[i + 1].blocks[0][0]) - d.blocks.at(-1)[1]);
  const warm = sum(ds.map(d => d.blocks[12][0] - d.blocks[0][0]));
  const timed = totals.q0.wall_ns + totals.or4.wall_ns;
  const count = sum(ds.map(d => d.readback.canary_pairs));
  check(Math.min(...tails) > 0 && span === timed + warm + sum(tails));
  return {ops_per_launch: ops, launches_per_batch: 4, observer_samples: watch.samples.length,
    pairs, totals, q0_minus_or4: delta, sample_MHz_by_trim: mapKeys([1, 2, 3, 4, 5], k => clocks(ds, k)),
    mixed_arms_only: {timed_launches: totals.q0.launches + totals.or4.launches,
      warm_launches: count - totals.q0.launches - totals.or4.launches,
      verified_launches: count, checked_words: count * words, timed_ns: timed,
      warm_and_transition_ns: warm, readback_and_other_ns: sum(tails),
      min_tail_ns: Math.min(...tails), max_tail_ns: Math.max(...tails),
      through_saved_finish_ns: span,
      aggregate_milli_TOPS_floor: Number(BigInt(count) * BigInt(ops) / BigInt(span))}};
}

function summary(xs) {
  check(xs.length > 0);
  return {n: xs.length, min_ns: Math.min(...xs), max_ns: Math.max(...xs), total_ns: sum(xs)};
}
const band = x => x < 1e6 ? 'short' : x < 50e6 ? 'middle' : 'long';
const bands = xs => mapKeys(['short', 'middle', 'long'], k => summary(xs.filter(x => band(x) === k)));

// R39: anchor each gap at the following batch. Retain half-ns precision
// by forming the difference in doubled units before the pooled median.
function neighbors(rows) {
  const result = {n: rows.length};
  for (const key of ['event', 'batch', 'residual']) {
    const v = rows.map(t => t[key]).sort((a, b) => a - b);
    const m = Math.floor(v.length / 2);
    result[key] = {shorter: v.filter(t => t < 0).length, equal: v.filter(t => t === 0).length,
      longer: v.filter(t => t > 0).length, sum_twice_ns: sum(v),
      median_ns: (v[m] + v[v.length - 1 - m]) / 4};
  }
  check(result.event.sum_twice_ns + result.residual.sum_twice_ns === result.batch.sum_twice_ns);
  return result;
}

function batches() {
  const trial = 'f2ed951f32e5fa449dba7958156a262c1d5715056cd51ce9db46f734c7158b07';
  read('r39/full_trial.py', trial);
  const doc = read('r39/hot02.json.gz', 'cd2cde1cb843c2eb7b0ba44f748bd79ef886bfca8900c5762c322e4385c35b5e');
  const mac = 170 * 16 * 160 * 256 * 65536;
  check(doc.complete && !doc.scored && doc.code['full_trial.py'] === trial && doc.macs_per_launch === mac);
  const allGaps = [], allDiffs = [], windows = [];
  for (const [i, w] of doc.windows.entries()) {
    if (w.phase !== 'steady') continue;
    const warm = doc.windows[i - 1], b = w.batches;
    check(warm.phase === 'warm' && warm.tag === w.tag && warm.side === w.side && warm.stop_ns <= w.start_ns);
    check(b.length === 198 && w.launches === 792 && [w.start_ns, w.stop_ns].every(Number.isSafeInteger));
    const t = b.map(([start, end, event], j) => {
      const gap = start - (j ? b[j - 1][1] : w.start_ns);
      check([start, end, event].every(Number.isSafeInteger) && gap >= 0 && event > 0 &&
        end - start >= event && end <= w.stop_ns && (j === 197 || end - w.start_ns < 21e9));
      return {gap, event, batch: end - start};
    });
    const gaps = t.map(a => a.gap);
    const centers = [], large = [], steps = {};
    for (let j = 0; j < t.length; ++j) {
      if (band(gaps[j]) === 'short') continue;
      if (large.length) {
        const last = large.at(-1), distance = j - last;
        check(distance === (band(gaps[last]) === 'long' ? 2 : 3));
        steps[distance] = (steps[distance] || 0) + 1;
      }
      large.push(j);
      if (!j || j === t.length - 1 || band(gaps[j]) !== 'middle' ||
          band(gaps[j - 1]) !== 'short' || band(gaps[j + 1]) !== 'short') continue;
      const contrast = f => (f(t[j]) - f(t[j - 1])) + (f(t[j]) - f(t[j + 1]));
      centers.push({event: contrast(a => a.event), batch: contrast(a => a.batch),
        residual: contrast(a => a.batch - a.event)});
    }
    const long = large.filter(j => band(gaps[j]) === 'long');
    check(long.length === 1 && steps[2] === 1 && steps[3] === 64);
    const event_ns = sum(t.map(a => a.event)), batch_ns = sum(t.map(a => a.batch));
    const wall_ns = w.stop_ns - w.start_ns, tail_ns = w.stop_ns - b.at(-1)[1];
    const sums = {launches: w.launches, wall_ns, event_ns, batch_ns, residual_ns: batch_ns - event_ns,
      first_ns: gaps[0], between_ns: sum(gaps.slice(1)), tail_ns};
    check(wall_ns === batch_ns + sum(gaps) + tail_ns && wall_ns - tail_ns >= 21e9);
    windows.push({tag: w.tag, side: w.side, sums, gaps: bands(gaps), long_batch_1based: long[0] + 1,
      steps_after_ge_1ms: steps, step_two_follows_long: true,
      margin_at_last_check_ns: wall_ns - tail_ns - 21e9, neighbors: neighbors(centers)});
    allGaps.push(...gaps);
    allDiffs.push(...centers);
  }
  check(windows.map(w => w.tag + w.side).join() === 'upstream0,r29both0,r29both1,upstream1');
  check(allDiffs.length === 259 && allGaps.length === 792);
  const totals = mapKeys(['upstream', 'r29both'], tag =>
    combine(windows.filter(w => w.tag === tag).map(w => w.sums)));
  const delta = difference(totals.r29both, totals.upstream);
  check(delta.launches === 0);
  delete delta.launches;
  const waits = summary(doc.rechecks.map(r => r.wait_ns));
  return {qualification: null, macs_per_launch: mac, launches_per_batch: 4, gap_cutoffs_ns: [1e6, 50e6],
    windows, total_by_tag: totals, candidate_minus_upstream: delta,
    pooled_TMAC_per_s: mapKeys(Object.keys(totals), k => mapKeys(['wall', 'batch', 'event'],
      c => totals[k].launches * mac / (1000 * totals[k][c + '_ns']))),
    gaps: bands(allGaps), neighbors: neighbors(allDiffs), rechecks_all_phases: waits,
    recheck_window_mapping: null,
    every_margin_below_smallest_wait: windows.every(w => w.margin_at_last_check_ns < waits.min_ns)};
}

console.log(JSON.stringify({or4: or4(), batches: batches()}));
