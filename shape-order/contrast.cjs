// node contrast.cjs RELEASE   (RELEASE contains r38)
// Public DV2-P0 FP4 screening only. No device access or external packages.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');

const pins = {
  'pair_refs.json': 'f49a16f7744c5471a9468a296da0af28a4c370377836bfe8a30fded8184e60f1',
  'batch01/sparse-screen.json.gz': '8662239903b098a477a77668f46250f964e3387d737599f9f29a498bb7529fdd',
  'batch01/observer-all.json.gz': 'f0e8e8ac1de6976010378bb120b6032522457ace3d9f0d48018d0f98408a4e26',
};
const seeds = [900499, 542031];
// Frozen permutations from pair_trial.order. Strata are A+, A-, B+, B-.
const forward = [
  ['snake4','rows2','rows4','rows8','snake2','snake8'],
  ['rows4','snake2','rows8','rows2','snake8','snake4']
];
const order = forward.flatMap(a => [a, a.slice().reverse()]);
const arms = ['rows2','snake2','rows4','snake4','rows8','snake8'];
const work = 4380866641920, batch = 16, words = 8355840;
const sum = a => a.reduce((x,y) => x+y, 0);
const pct = (time, base) => 100 * (base / time - 1);
const digest = b => createHash('sha256').update(b).digest('hex');
const byArm = fn => Object.fromEntries(arms.map(k => [k, fn(k)]));

function load(root) {
  const read = name => readFileSync(join(root, 'r38', 'DV2-P0', name));
  function data(name) {
    const bytes = read(name);
    assert.equal(digest(bytes), pins[name]);
    return JSON.parse((name.endsWith('.gz') ? gunzipSync(bytes) : bytes).toString('utf8'));
  }
  const refs = data('pair_refs.json'), d = data('batch01/sparse-screen.json.gz');
  const obs = data('batch01/observer-all.json.gz');
  assert.equal(d.manifest, pins['pair_refs.json']);
  assert.equal(refs.source, digest(read('pair_cases.py')));
  assert.equal(d.script, digest(read('pair_trial.py')));
  assert.equal(d.controller, digest(read('paired_local.py')));
  assert.equal(obs.script, d.controller);
  assert.deepEqual(d.images, refs.images.sparse);
  assert.deepEqual(Object.keys(d.images).sort(), arms.slice().sort());
  assert.equal(new Set(Object.values(d.images)).size, 6);
  assert(d.complete === true && d.stage === 'screen' && d.kind === 'sparse' && d.selected === null);
  assert.deepEqual(d.observer, [173,184]);
  return {refs,d,obs};
}

function guard(obs, [lo,hi]) {
  // The surrounding run stopped later in sparse-confirm. This screen finished.
  assert(obs.complete === false && obs.seen_self === true);
  const samples = obs.samples;
  assert(0 <= lo && lo < hi && hi <= samples.length);
  let busy = 0;
  for (const [i,[t,v]] of samples.entries()) {
    assert(Number.isSafeInteger(t) && (i === 0 || t > samples[i-1][0]));
    assert(v.limit === 400 && v.C >= 0 && v.C < 65 && v.other_compute >= 0 &&
           v.other_compute < .5 && v.other_engines >= 0 && v.other_engines < 35);
    busy = v.other_engines >= 15 ? busy+1 : 0;
    assert(busy < 5);
  }
  const part = samples.slice(lo,hi).map(x => x[1]);
  const high = k => Math.max(...part.map(v => v[k]));
  return {screen_samples:part.length, screen_peak_C:high('C'),
          max_other_compute:high('other_compute'), max_other_engines:high('other_engines'),
          enclosing_run_complete:obs.complete};
}

function verify(rows, refs) {
  assert.equal(rows.length, 24);
  let last = 0, tails = 0, maxTail = 0, switchGap = 0;
  const gaps = [], times = byArm(() => []);
  for (const [i,r] of rows.entries()) {
    const seed = seeds[Math.floor(i/12)], k = order[Math.floor(i/6)][i%6];
    assert(r.seed === seed && r.name === k);
    const g = refs.cases['sparse'+seed];
    assert(g.ops === work && g.words === words && g.seed === seed && g.z === 1020 && g.k === 1024);
    assert(r.observed === g.expected && r.reference === r.observed && r.raw_verified === words);
    assert(r.fault_rejected === true && r.launches === batch && r.all_checked === batch &&
           r.operations === work*batch);
    assert.deepEqual(r.telemetry, []);
    assert.equal(r.batch_end_ns.length, 1);
    const end = r.batch_end_ns[0], tail = r.wall_ns-end;
    assert([r.start_ns,r.stop_ns,r.wall_ns,end].every(Number.isSafeInteger));
    assert(last <= r.start_ns && r.stop_ns-r.start_ns === r.wall_ns);
    assert(0 < end && end < 1e9 && 0 <= tail && tail < 1e8);
    // start/stop are stage-relative. end is batch-relative. Never charge
    // pre-launch gaps or the next input's setup to a timed arm.
    if (i === 12) switchGap = r.start_ns-last;
    else if (i) gaps.push(r.start_ns-last);
    last = r.stop_ns;
    tails += tail;
    maxTail = Math.max(maxTail,tail);
    times[k].push(r.wall_ns);
  }
  const timed = sum(Object.values(times).map(sum));
  assert.equal(last-rows[0].start_ns, timed+sum(gaps)+switchGap);
  return {times, timing:{batches:rows.length, launches:rows.length*batch, batch_ops:batch*work,
          checked_words:words*batch*rows.length, timed_ns:timed, telemetry_in_batches:0,
          tail_total_ns:tails, tail_max_ns:maxTail, input_switch_gap_ns:switchGap,
          within_input_gap_ns:sum(gaps), three_largest_within_input_gaps_ns:gaps.sort((a,b)=>b-a).slice(0,3)}};
}

function contrast(times, name, base) {
  const a = times[name], b = times[base];
  const slow = Math.max(...a), fast = Math.min(...b);
  return {name, base, wins:a.filter((v,j) => v < b[j]).length,
    by_stratum_pct:a.map((v,j) => pct(v,b[j])),
    by_input_pct:[0,2].map(i => pct(a[i]+a[i+1], b[i]+b[i+1])),
    pooled_pct:pct(sum(a),sum(b)), saved_ns_per_launch:(sum(b)-sum(a))/(4*batch),
    slow_vs_fast_pct:pct(slow,fast), fastest_base_minus_slowest_batch_ns:fast-slow};
}

function position(times) {
  // Average mirror slots within each input to cancel its linear order trend.
  // For a common additive position effect, differencing at the same position
  // removes it. Subtract the two input means to remove the input offset.
  // Six directed arm differences form one cycle. Units below are ns x 12.
  const inputDifference = sum(arms.map(k => {
    const [a,b,c,d] = times[k];
    return c+d-a-b;
  }));
  const edges = new Map();
  for (let j=0;j<6;j++) {
    const a = forward[0][j], b = forward[1][j];
    const change = times[b][2]+times[b][3]-times[a][0]-times[a][1];
    edges.set(a, [b,6*change-inputDifference]);
  }
  const fit = {rows4:0};
  let k = 'rows4';
  for (let j=0;j<6;j++) {
    const [next,change] = edges.get(k);
    const value = fit[k]+change;
    if (j<5) assert(!Object.hasOwn(fit,next));
    else assert(next === 'rows4' && value === 0);
    fit[next] = value;
    k = next;
  }
  const residuals = Array.from(edges.values(), e => e[1]);
  const spread = Math.max(...residuals)-Math.min(...residuals);
  // With no arm effect the six input differences would have to agree.
  // Each extreme difference combines two mirror means, so at least one
  // mirror mean must then miss by spread/4. This is a bound, not a p-value.
  return {mirror_means:12, residual_df:0, common_position_only_min_max_error_ns:spread/48,
    vs_rows4_ns_per_launch:byArm(a => fit[a]/(12*batch)),
    snake_savings_ns_per_launch:[2,4,8].map(n => (fit['rows'+n]-fit['snake'+n])/(12*batch)),
    reverse_minus_forward_mean_batch_ns:[0,2].map(i => sum(arms.map(a => times[a][i+1]-times[a][i]))/6)};
}

function tests(d, refs, obs) {
  function reject(change) {
    const rows = structuredClone(d.rows);
    change(rows);
    assert.throws(() => verify(rows,refs),assert.AssertionError);
  }
  reject(r => { [r[0],r[1]] = [r[1],r[0]]; });
  reject(r => { r[23].batch_end_ns[0] = r[23].wall_ns+1; });
  reject(r => { r[12].start_ns = r[11].stop_ns-1; r[12].stop_ns = r[12].start_ns+r[12].wall_ns; });
  reject(r => { r[23].all_checked--; });
  reject(r => { r[23].observed = ''; });
  const bad = structuredClone(obs);
  bad.samples[d.observer[1]-1][1].C = 65;
  assert.throws(() => guard(bad,d.observer),assert.AssertionError);
  // Pure position, input and direction offsets with one known arm saving.
  const trial = byArm(k => order.map((row,j) =>
    32000000+j*5000+row.indexOf(k)**2*3000-(k === 'snake2' ? batch*200 : 0)));
  assert.deepEqual(position(trial).snake_savings_ns_per_launch, [200,0,0]);
  assert.equal(contrast({a:[1,2,3,4],b:[3,4,5,6]},'a','b').fastest_base_minus_slowest_batch_ns,-1);
}

function audit(root) {
  const {refs,d,obs} = load(root);
  const monitor = guard(obs,d.observer);
  const {times,timing} = verify(d.rows,refs);
  const rates = byArm(k => work*batch*4/(1000*sum(times[k])));
  assert.deepEqual(rates,d.summary.synthetic_TOPS);
  const rank = arms.slice().sort((a,b) => rates[b]-rates[a]);
  assert(rank[0] === d.summary.candidate && d.summary.baseline === 'rows4');
  assert.equal(d.summary.single_contiguous_window_per_arm,false);
  assert.equal(d.summary.change_pct,100*(rates[rank[0]]/rates.rows4-1));
  const comparisons = [
    ...[2,4,8].map(n => contrast(times,'snake'+n,'rows'+n)),
    ...['rows4','rows8','snake4','snake8'].map(k => contrast(times,'snake2',k)),
    contrast(times,'rows2','rows4'), contrast(times,'rows8','rows4')
  ];
  const savings = comparisons.slice(0,3).map(c => c.saved_ns_per_launch);
  tests(d,refs,obs);
  return {screen_only:true, order, monitor, timing, pooled_tops:rates, rank, comparisons,
    interaction_ns_per_launch:{two_minus_four:savings[0]-savings[1], two_minus_eight:savings[0]-savings[2],
      four_minus_eight:savings[1]-savings[2]}, position:position(times)};
}

try {
  assert.equal(process.argv.length,3);
  console.log(JSON.stringify(audit(process.argv[2])));
} catch {
  console.error('Screen audit failed. Expected the pinned DV2-P0 records and source files under RELEASE/r38.');
  process.exitCode = 1;
}
