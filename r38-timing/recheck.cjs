'use strict';
// node recheck.cjs R38_ROOT
// Only the pinned public archive is opened. The counterfactual is arithmetic,
// not another observed window. All time differences below are durations.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');

const PIN = '4be909d194e8c07589c64707f77a51b2749807b37d3908bddaf28c6d36768a57';
const PERIOD = 21_000_000_000n;
const fields = ['W', 'clock', 'C', 'util', 'flags', 'limit'];
function ns(value) {
  assert(Number.isSafeInteger(value) && value >= 0);
  return BigInt(value);
}

function locate(d) {
  assert(d.complete && d.seen && d.scored === false);
  assert.equal(d.groups, 16);
  assert.equal(d.rechecks.length, 1);
  const retry = d.rechecks[0];
  const wait = ns(retry.wait_ns);
  assert(wait > 0n && wait < 350_000_000n && retry.new_noncompute_rows > 0);
  // guarded_confirm.Monitor.fresh records the index before Live.guard appends
  // the sample. Exclude 12 forced idle samples and the final release sample.
  // No comparison between rounded monotonic stamps and perf_counter_ns.
  assert(Number.isInteger(retry.sample) && retry.sample >= 12 &&
         retry.sample < d.samples.length-1);
  const probe = d.samples[retry.sample][1];
  const vector = fields.map(key => probe[key]);
  assert(vector.every(Number.isFinite));
  for (const [k, name] of [['valid_load', 'other_engines'], ['compute', 'other_compute']]) {
    const high = Math.max(retry[k+'_before'], retry[k+'_after']);
    assert.equal(Number(high.toFixed(4)), probe[name]);
  }

  let sites = 0, matches = 0, maxSlack = 0n;
  const fits = [];
  function consider(row, phase, where, gap, sample) {
    assert(gap >= 0n && sample.length === fields.length);
    sites++;
    const same = vector.every((v, i) => v === sample[i]);
    if (same) matches++;
    if (gap >= wait) fits.push({row, phase, where, gap, same});
  }

  // steady_partition.Device.entry calls meter once before the windows.
  // The rest of the entry outside warm and timed is an upper bound on that
  // call. In each window meter precedes the batch start, or the final sync.
  // The measured wait and these gaps use the same perf_counter_ns source.
  assert.deepEqual(d.rows.map(r => r.requested), [1,8,8,1,1,2,2,1]);
  for (const row of d.rows) {
    const slack = ns(row.end_ns)-ns(row.start_ns)-ns(row.warm.wall_ns)-ns(row.timed.wall_ns);
    assert(slack >= 0n && slack < wait);
    if (slack > maxSlack) maxSlack = slack;
    for (const phase of ['warm', 'timed']) {
      const window = row[phase];
      const duration = phase === 'warm' ? 1_500_000_000n : PERIOD;
      let previous = 0n;
      for (const [start, end, event, sample, valid] of window.batches) {
        assert(previous < duration && ns(start) < ns(end));
        assert(ns(event) > 0n && ns(event) <= ns(end)-ns(start));
        assert.deepEqual(valid, [16,0,0,0,0]);
        consider(row, phase, 'pre_batch', ns(start)-previous, sample);
        previous = ns(end);
      }
      assert(previous >= duration);
      consider(row, phase, 'closing', ns(window.wall_ns)-previous, window.after);
    }
  }
  assert.equal(fits.length, 1);
  const hit = fits[0];
  assert(hit.same && hit.phase === 'timed' && hit.where === 'pre_batch');
  assert(hit.row.kind === 'fp4' && hit.row.requested === 1);
  return {window:hit.row.timed, wait, attribution:{
    kind:hit.row.kind, blocks_per_sm:hit.row.requested, phase:hit.phase, site:hit.where,
    wait_ns:wait, containing_gap_ns:hit.gap, max_entry_slack_ns:maxSlack,
    sites_checked:sites, six_field_matches:matches, gaps_fitting_wait:fits.length
  }};
}

function analyze(d) {
  const {window, wait, attribution} = locate(d);
  const fp = d.rows.filter(r => r.kind === 'fp4');
  assert.equal(fp.length, 4);
  assert(fp.every(r => r.ops === 11_682_311_045_120));
  function sum(blocks) {
    const arms = fp.filter(r => r.requested === blocks);
    assert.equal(arms.length, 2);
    return arms.reduce(([n,t],r) =>
      [n+BigInt(r.timed.batches.length), t+ns(r.timed.wall_ns)], [0n,0n]);
  }
  const [a, ta] = sum(1), [b, tb] = sum(8);
  // Equal work per batch. One block wins strictly iff a*tb > b*(ta-cut).
  const deficit = b*ta-a*tb;
  assert(deficit > 0n && a+1n === b);
  const first = deficit/b+1n;
  assert(a*tb <= b*(ta-first+1n) && a*tb > b*(ta-first));
  const stop = ns(window.batches.at(-1)[1]);
  const tail = ns(window.wall_ns)-stop;
  const short = stop-wait;
  const minNext = PERIOD-short;
  assert(short > 0n && minNext > 0n);

  // Hold every other duration fixed. The loop tests the batch end before
  // the closing meter and sync. Replace that old closing cost, do not double
  // count it. Added gross time = next pre-batch meter + batch through its
  // checks + replacement closing meter and sync. The new tail is unknown.
  const base = ta-wait-tail;
  const tie = tb-base;
  assert(tie-tail > minNext);
  assert((a+1n)*tb === b*(base+tie));
  assert((a+1n)*tb > b*(base+tie-1n));
  return {sensitivity_only:true, qualification:null, attribution,
    fixed_batches:{one:a, eight:b, first_strict_win_cut_ns:first,
      one_faster_without_wait:a*tb > b*(ta-wait),
      shortened_stop_ns:short, shortened_wall_ns:short+tail,
      meets_21s_stop:short >= PERIOD},
    one_more_batch:{replaced_closing_ns:tail, min_precheck_plus_batch_ns:minNext,
      gross_including_new_closing_tie_ns:tie,
      gross_including_new_closing_max_win_ns:tie-1n,
      same_closing_precheck_plus_batch_max_win_ns:tie-tail-1n}};
}

try {
  assert.equal(process.argv.length, 3);
  const raw = fs.readFileSync(path.join(process.argv[2], 'DV2-Frontier', 'holdout01.json.gz'));
  assert.equal(createHash('sha256').update(raw).digest('hex'), PIN);
  const result = analyze(JSON.parse(gunzipSync(raw)));
  console.log(JSON.stringify(result, (_, x) => {
    if (typeof x !== 'bigint') return x;
    assert(Number.isSafeInteger(Number(x)));
    return Number(x);
  }, 2));
} catch {
  console.error('Expected the pinned R38 holdout archive and a consistent timing record.');
  process.exitCode = 1;
}
