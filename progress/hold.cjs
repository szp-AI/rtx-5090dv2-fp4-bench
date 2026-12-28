'use strict';
// node hold.cjs REPO. Read only the three pinned public files. No device imports.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const pins = {
  'k780_device.py':'5b4b61ec5d5567c0d20b198e2bb40234a0f65a5eae766808e2c0e5297a211278',
  'k780_mix.py':'c2229ac582f1f3bcbefe8afcc879d44adde096e1e5bd513207d578fbe6bc3fe1',
  'k780_idle_mix.json':'304c7883ebe826f800e94041419a7c4647b869674e9820029f61ea6a410bac38'
};
const roles = [
  ['u8_8c_0d', 8,32,0,183,48,800],
  ['u8_8c_8d', 8,32,8,178,40,800],
  ['nv4_4c_0d',4,128,0,183,48,3352]
];
const min = (a,b) => a<b ? a : b;
const max = (a,b) => a>b ? a : b;
const ceil = (a,b) => (a+b-1n)/b;
const plus = ([a,b],[c,d]) => [a+c,b+d];
const minus = ([a,b],[c,d]) => [a-d,b-c];
const zero = [0n,0n];
function intersect([a,b],[c,d]) {
  const lo=max(a,c), hi=min(b,d);
  assert.ok(lo<=hi,'incompatible rounded measurements');
  return [lo,hi];
}
// The pinned record uses plain decimals with at most six decimal places.
function scaled(n,digits) {
  const [a,b='']=String(n).split('.');
  assert.ok(/^\d+$/.test(a) && /^\d*$/.test(b) && b.length<=digits);
  return BigInt(a+b.padEnd(digits,'0'));
}
const printed = (center,half) => [center-half,center+half];
const psPerSecond=10n**12n, psPerMs=10n**9n;
// Rate in TOPS equals total operations divided by picoseconds. Invert a
// four-place displayed rate only to cross-check and tighten direct times.
// Add 1e-9 TOPS to each half-width for the producer's binary64 arithmetic.
function byRate(ops,rate) {
  const center=scaled(rate,4)*100000n, err=50001n;
  assert.ok(center>err && 0n<ops && ops<2n**53n && center<5000n*10n**9n);
  return [ops*10n**9n/(center+err),ceil(ops*10n**9n,center-err)];
}
function ns(ps) {
  assert.ok(ps%1000n===0n && Number.isSafeInteger(Number(ps/1000n)));
  return Number(ps/1000n);
}
function one(doc,h,[label,chains,k,dots,n,each,target]) {
  const r=doc.profiles[label], z=h.windows;
  assert.deepEqual([h.label,r.inst,r.chains,r.dp_per_mma,z.length],
                   [label,label.split('_')[0],chains,dots,n]);
  const warps=doc.blocks*(doc.threads/32);
  const mat=doc.N*32*2*16*8*k, dot=doc.N*32*dots*32*8;
  assert.deepEqual([r.mat_ops_per_warp,r.dot_ops_per_warp,h.per_launch_ops],
                   [mat,dot,warps*(mat+dot)]);
  const matrix=BigInt(warps*mat)*BigInt(each), work=BigInt(h.per_launch_ops)*BigInt(each);
  const count=BigInt(n), matrixOps=count*matrix;
  let clock=zero, events=zero, time=0n, elapsedSum=0n, eventSum=0n;
  let gridTicks=0n, best=null;
  const centers=[];
  for (const w of z) {
    assert.equal(w.launches,each);
    assert.equal(w.launches%4,0);
    const t=scaled(w.t,6)*1000000n, elapsed=scaled(w.elapsed,6)*1000000n;
    const event=scaled(w.event_ms,6)*1000n;
    // perf_counter times rounded to microseconds; event_ms to nanoseconds.
    // One extra ps on the host difference allows binary64 subtraction error.
    const dt=intersect(printed(elapsed,500001n),byRate(work,w.wall_T));
    const ev=intersect(printed(event,500n),byRate(work,w.event_T));
    assert.ok(dt[0]>=240000000000n && ev[1]<dt[0]);
    assert.ok(clock[1]<45n*psPerSecond,'extra sample after stop');
    clock=intersect(plus(clock,dt),printed(t,500001n));
    events=plus(events,ev);
    best=best===null ? ev[0] : min(best,ev[0]);
    centers.push([t-time,event]);
    eventSum+=event;
    elapsedSum+=elapsed;
    time=t;
    // Conditional compatibility only. A float32 interval >=16 ms is
    // a multiple of 2^-19 ms. No individual batch time was published.
    const grid=1n<<19n;
    const ticks=ceil(ev[0]*grid,psPerMs);
    assert.equal(ticks,ev[1]*grid/psPerMs,'grid compatibility');
    gridTicks+=ticks;
  }
  assert.ok(clock[0]>=45n*psPerSecond);
  const residual=minus(clock,events);
  // Rounding up the allowed time gives a lower bound on the deficit.
  const allowance=ceil(matrixOps,BigInt(target));
  const wallGap=clock[0]-allowance, eventGap=events[0]-allowance;
  assert.ok(eventGap>0n && wallGap>0n);
  function section(i,j) {
    const [a,b]=centers.slice(i,j).reduce(plus,zero);
    return {windows:j-i,wall_ns:ns(a),event_ns:ns(b),residual_ns:ns(a-b)};
  }
  const half=Math.floor(n/2);
  return {
    label,windows:n,launches:n*each,batches:n*each/4,ops:count*work,matrix_ops:matrixOps,
    wall_ns:ns(time),event_ns:ns(eventSum),residual_ns:ns(time-eventSum),
    sum_elapsed_minus_t_ns:ns(elapsedSum-time),
    wall_ps:clock,event_ps:events,residual_ps:residual,
    grid_ticks_if_all_batches_at_least_16ms:gridTicks,
    matrix_target_TOPS:target,minimum_wall_gap_ps:wallGap,minimum_event_gap_ps:eventGap,
    residual_share_of_gap_upper_ppm:ceil(1000000n*residual[1],wallGap),
    fastest_event_repeated_share_of_gap_upper_ppm:ceil(1000000n*(clock[1]-count*best),wallGap),
    first:section(0,1),last:section(n-1,n),front:section(0,half),back:section(n-half,n),
    interior:section(1,n-1)
  };
}
function replay(d) {
  assert.deepEqual([d.lane_checks,d.N,d.SMs,d.blocks,d.threads,d.holds.length],
                   [true,2048,170,1360,128,3]);
  const holds=roles.map((role,j)=>one(d,d.holds[j],role));
  const [u,,f]=holds;
  assert.equal(u.launches,f.launches);
  assert.equal(f.matrix_ops,4n*u.matrix_ops);
  const matched={
    windows:u.windows,launches:u.launches,launches_per_window:u.launches/u.windows,
    fp4_to_int8_logical_work:4,fp4_minus_int8_wall_ps:minus(f.wall_ps,u.wall_ps),
    fp4_minus_int8_event_ps:minus(f.event_ps,u.event_ps),
    fp4_minus_int8_residual_ps:minus(f.residual_ps,u.residual_ps)
  };
  return {
    scope:'Separate measured synthetic controls. Mixed dot products excluded from matrix work.',
    qualification:null,
    precision:'ns uses printed t and event_ms. ps bounds cover decimal rounding, not clock accuracy.',
    residual:'Wall minus event spans includes cross-clock differences. Not isolated host time.',
    sections:'Equal-sized front and back omit the odd middle window. Interior omits both endpoints.',
    holds,matched
  };
}
if (require.main===module) {
  assert.equal(process.argv.length,3,'node hold.cjs REPO');
  let doc;
  for (const [name,pin] of Object.entries(pins)) {
    const bytes=fs.readFileSync(path.join(process.argv[2],name));
    assert.equal(createHash('sha256').update(bytes).digest('hex'),pin,name);
    if (name.endsWith('.json')) doc=JSON.parse(bytes);
  }
  console.log(JSON.stringify(replay(doc),(_,v)=>typeof v==='bigint'?v.toString():v));
}
module.exports={replay};
