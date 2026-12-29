// Node 24. Read-only reconciliation of the two local miner projections.
// node fixed_check.cjs RELATIVE_GZ EPOCH SERIES CLOCK_STEPS ANCHOR [python.json]
// Only the preselected (ANCHOR, ANCHOR + 86400] day is counted. No external
// settlement is inferred, and clock corrections never move these endpoints.
'use strict';
const fs = require('node:fs');
const {gunzipSync} = require('node:zlib');
const {isDeepStrictEqual: same} = require('node:util');
const DAY = 86400, HOUR = 3600, TICKS = 10000000;
const UNIT = 1n << 53n, DEN = BigInt(DAY)*10n**12n;
const names = new Map([
  ['ok','accepted'], ['stale','stale'], ['invalid','invalid'], ['error','ERROR'], ['closed','ERROR'],
]);
const kinds = new Set(names.values());
const fields = ['accepted','supported','stale','invalid','errors','gap_s','unpaired_s'];
class Rejected extends Error {}
function need(ok, why) { if (!ok) throw new Rejected(why); }
function nat(x) { return Number.isSafeInteger(x) && x >= 0; }
function decimal(s) {
  need(/^\d+$/.test(s) && nat(Number(s)), 'invalid interval argument');
  return Number(s);
}
function read(file, compressed = false) {
  const bytes = fs.readFileSync(file);
  const data = (compressed ? gunzipSync(bytes) : bytes).toString('utf8').replace(/^\uFEFF/, '');
  // Do not allow 2^53+1 to round to 2^53 or a floating token to stand in
  // for an integer counter. Other meter fields may be floating point.
  return JSON.parse(data, (key, value, context) => {
    if (typeof value !== 'number') return value;
    need(context && typeof context.source === 'string', 'Node with JSON source context required');
    if (compressed && key === 'unit') {
      need(context.source === String(UNIT), 'work unit');
      return UNIT;
    }
    return /[.eE]/.test(context.source) ? new Number(value) : value;
  });
}
function normalize(part, relative, epoch, closed) {
  need(Array.isArray(part.reports) && Array.isArray(relative ? part.outcomes : part.events),
       'session columns');
  const offset = relative ? epoch : 0;
  const convert = t => {
    need(nat(t) && nat(t+offset), 'invalid second');
    return t+offset;
  };
  const start = convert(relative ? part.first : part.a);
  const stop = convert(relative ? part.last : part.z);
  need(start <= stop, 'session duration');
  if (relative) {
    need(Array.isArray(part.jobs) && part.jobs.length &&
         Boolean(part.version) === Boolean(part.reports.length), 'job coverage');
    let last = start;
    for (const job of part.jobs) {
      const time = convert(job);
      need(last <= time && time <= stop, 'job scope');
      last = time;
    }
  }
  const events = [], accepted = [], invalid = [];
  const okIndex = [], badIndex = [];
  let last = start;
  for (const row of relative ? part.outcomes : part.events) {
    const time = convert(row[0]), name = relative ? names.get(row[1]) : row[1];
    need(Array.isArray(row) && row.length === (relative ? 4 : 2) && kinds.has(name) &&
         last <= time && time <= stop, 'event sequence');
    if (name === 'accepted') {
      if (relative) need(time >= convert(part.jobs[0]) && nat(row[2]), 'unassigned receipt');
      accepted.push(time);
      okIndex.push(events.length);
    }
    if (name === 'invalid') {
      invalid.push(time);
      badIndex.push(events.length);
    }
    events.push([time,name]);
    last = time;
  }
  const reports = [];
  for (const r of part.reports) {
    const time = convert(r[0]), previous = reports.at(-1);
    need(Array.isArray(r) && (relative ? r.length === 10 : r.length >= 4) &&
         start <= time && time <= stop && nat(r[2]) && nat(r[3]), 'cumulative fields');
    if (relative) need(r[1] === null || (Number(r[1]) >= 0 && Number(r[1]) < 50000), 'display');
    if (previous) need(time > previous[0] && time-previous[0] <= 70 &&
                       r[2] >= previous[1] && r[3] >= previous[2], 'report sequence');
    // Counter h designates a cut immediately after the h-th event. Events
    // on either side may have the same wall-clock second as this report.
    for (const [hits,h] of [[accepted,r[2]], [invalid,r[3]]]) {
      need(h <= hits.length && (!h || hits[h-1] <= time) &&
           (h === hits.length || hits[h] >= time), 'counter outside event prefix');
    }
    // Last included and first excluded events must not interleave.
    // Use original row ordinals, keeping stale/error gaps and second ties.
    const lastIn = Math.max(okIndex[r[2]-1] ?? -1, badIndex[r[3]-1] ?? -1);
    const firstOut = Math.min(okIndex[r[2]] ?? events.length, badIndex[r[3]] ?? events.length);
    need(lastIn < firstOut, 'ambiguous joint counter prefix');
    reports.push([time,r[2],r[3]]);
  }
  need(reports.length || !events.length, 'reportless events');
  if (!relative && (part.latency_ms !== undefined || part.reasons !== undefined)) {
    const errors = events.filter(e => e[1] === 'ERROR').length;
    need(Array.isArray(part.reasons) && part.reasons.length === errors &&
         Array.isArray(part.latency_ms) && part.latency_ms.length === events.length-errors,
         'detail length');
  }
  return {start, stop, closed, events, reports, source:part};
}
function projection(parts, relative, epoch, left, right) {
  need(Array.isArray(parts) && parts.length, 'missing sessions');
  // Validate every process, including any reportless suffix. A successor
  // still establishes closure even when it contributes no coverage.
  const all = parts.map((p,i) => normalize(p,relative,epoch,i+1 < parts.length));
  for (let i=1; i<all.length; i++) need(all[i-1].stop <= all[i].start, 'session overlap');
  need(all[0].reports.length, 'missing initial report');
  let final = all.length - 1;
  while (!all[final].reports.length) {
    const suffix = all[final--];
    need(suffix.start > right && (!relative || suffix.source.version === null),
         'invalid reportless suffix');
  }
  const first = all[0].reports[0][0], end = all[final].reports.at(-1)[0];
  need(first <= left && end >= right, 'incomplete fixed day');
  return {first, end, all, selected:all.filter(s => s.start <= right && s.stop > left)};
}
function clockCoverage(clock, first, end) {
  need(clock.ticks_per_second === TICKS && nat(clock.span_ticks) &&
       clock.span_ticks === (end-first)*TICKS && Array.isArray(clock.steps), 'clock coverage');
  let prior = -Infinity;
  for (const step of clock.steps) {
    const [a,b] = step;
    need(Array.isArray(step) && step.length === 2 && Number.isSafeInteger(a) &&
         Number.isSafeInteger(b) && Math.max(a,b)>0 && Math.min(a,b)<=clock.span_ticks &&
         a>=prior, 'clock order');
    prior = b;
  }
}
function common(a,b,right) {
  const r = a.reports, s = b.reports;
  const len = Math.min(r.length,s.length);
  need(a.start === b.start && Boolean(r.length) === Boolean(s.length), 'session pairing');
  if (a.closed && b.closed) {
    need(a.stop === b.stop && r.length === s.length && same(a.events,b.events),
         'closed session changed');
  } else {
    need(Math.min(a.stop,b.stop) >= right, 'truncated session');
    if (!a.closed && !b.closed) {
      // All three order constraints must agree. Ties impose no direction.
      const signs = new Set([Math.sign(a.stop-b.stop),Math.sign(r.length-s.length),
                             Math.sign(a.events.length-b.events.length)]);
      signs.delete(0);
      const [short,long] = a.events.length<=b.events.length ? [a,b] : [b,a];
      const next=long.events[short.events.length];
      need(signs.size<=1 && same(short.events,long.events.slice(0,short.events.length)) &&
           (!next || next[0]>=short.stop), 'open snapshot conflict');
    } else {
      const [open, closed] = a.closed ? [b,a] : [a,b];
      need(open.stop <= closed.stop && open.reports.length <= closed.reports.length &&
           same(open.events,closed.events.slice(0,open.events.length)), 'not an open prefix');
      // An additional line in the final stamped second can be appended
      // later. A line in an earlier second cannot follow this snapshot.
      for (const key of ['reports','events']) {
        const next = closed[key][open[key].length];
        need(!next || next[0] >= open.stop, 'earlier line after snapshot');
      }
    }
  }
  for (let i=0; i<len; i++) {
    need(same(r[i],s[i]), 'different common reports');
    need((a.source.reports[i][1] === null) === (b.source.reports[i][1] === null), 'display presence');
  }
  const final = len ? r[len-1] : null;
  // Outside the day, another event appended in the common report second
  // need not have been seen by that report. Its cumulative count must match.
  const through = final ? Math.max(right,final[0]-1) : right;
  const before = row => row[0] <= through;
  const prefix = a.events.filter(before);
  need(same(prefix, b.events.filter(before)), 'event disagreement');
  const {latency_ms, reasons} = b.source;
  if (latency_ms !== undefined || reasons !== undefined) {
    const commonCount = Math.min(a.events.length,b.events.length);
    const commonRows = a.source.outcomes.slice(0,commonCount);
    const time = commonRows.filter(e => names.get(e[1]) !== 'ERROR').map(e => e[2]);
    const why = commonRows.filter(e => names.get(e[1]) === 'ERROR')
                          .map(e => e[1] === 'closed' ? 'closed' : 'other');
    need(same(time,latency_ms.slice(0,time.length)), 'event latency');
    need(same(why,reasons.slice(0,why.length)), 'error kind');
  }
  return final;
}
// Work in integer 100 ns ticks. Integrate physical time on successive
// visits to the civil clock, including repeated visits after a backstep.
const H = BigInt(TICKS);
function timeline(clock,origin,left,right) {
  const span = BigInt(clock.span_ticks);
  const lo = BigInt(left-origin)*H, hi = BigInt(right-origin)*H;
  let cursor = 0n, elapsed = 0n;
  const visits = [], jumps = [];
  function visit(stop) {
    const x = cursor > lo ? cursor : lo;
    const y = stop < hi ? stop : hi;
    if (x < y) elapsed += y-x;
    const begin = cursor > 0n ? cursor : 0n;
    const end = stop < span+H ? stop : span+H;
    if (begin < end) visits.push([begin,end]);
  }
  for (const step of clock.steps) {
    const [from,to] = step.map(BigInt);
    if (from === to) continue;
    visit(from);
    jumps.push(from < to ? [from,to] : [to,from]);
    cursor = to;
  }
  visit(span+H);
  const projected = hi + (hi-lo) - elapsed;
  const lower = hi < projected ? hi : projected;
  const upper = hi > projected ? hi : projected;
  if (projected <= lo || projected+H > span ||
      jumps.some(([x,y]) => (x<=lo+H && y>=lo-H) || (x<=upper+H && y>=lower-H)))
    return null;
  // Match the latest observation first, retaining the original visit order.
  function reachable(labels) {
    let j = visits.length-1;
    for (const t of [...labels].sort((x,y)=>y-x)) {
      const start = BigInt(t-origin)*H;
      while (j>=0 && (start>=visits[j][1] || start+H<=visits[j][0])) j--;
      if (j<0) return false;
    }
    return true;
  }
  return {elapsed,reachable,projected,until:Math.max(right,origin+Number(projected/H)+1)};
}

function sensitivity(a,b,clock,epoch,left,right,lastReport) {
  const omit = clock_status => ({clock_status,clock_sensitivity:null});
  const line = timeline(clock,b.first,left,right);
  if (!line) return omit('boundary_or_coverage');
  const hi = line.until;
  if (hi>Math.min(a.end,b.end) || !lastReport || lastReport[0]<hi)
    return omit('no_padding');
  const extra = p => p.all.filter(q=>q.start<=hi && q.stop>=left);
  const x = extra(a), y = extra(b);
  const labels = new Set();
  function mark(t) { if (left<=t && t<=hi) labels.add(t); }
  let low=0, high=0, final=null;
  try {
    need(x.length===y.length,'padding processes');
    for (const [i,p] of x.entries()) {
      const q=y[i];
      final=common(p,q,hi);
      if (!p.closed || !q.closed) need(final && final[0]>=hi,'padding report');
      mark(p.start);
      if (p.stop===q.stop) mark(p.stop);
      for (const job of p.source.jobs) mark(job+epoch);
      for (let k=0;k<Math.min(p.reports.length,q.reports.length);k++) mark(p.reports[k][0]);
      let seen=0;
      for (const [t,kind] of p.events) {
        mark(t);
        if (kind!=='accepted') continue;
        seen++;
        const tick=BigInt(t-b.first)*H;
        if (t>=left && tick<=line.projected+H) high++;
        if (t>left+1 && tick<=line.projected-H && seen<=final[1]) low++;
      }
    }
  } catch (e) {
    if (e instanceof Rejected) return omit('padding_disagreement');
    throw e;
  }
  if (!final || final[0]<hi) return omit('no_padding');
  if (!line.reachable(labels)) return omit('unreachable_label');
  need(low<=high && line.elapsed>0n,'time bounds');
  const work=line.elapsed*400000000000000n;
  const minimum=1n+(work-1n)/(H*UNIT);
  return {clock_status:'conditional',clock_sensitivity:{same_labels_minimum:Number(minimum),
          elapsed_receipt_range:[low,high],calibrated:false}};
}

function blank() { return Object.fromEntries(fields.map(k => [k,0])); }
function audit(doc,epoch,series,clock,left) {
  const right = left+DAY;
  need(nat(right) && doc.schema === 'peakminer-numeric-1' && doc.unit === UNIT &&
       doc.parts[0].first === 0, 'relative input');
  if (doc.binding !== undefined) need(doc.binding && doc.binding.epoch === epoch, 'epoch disagreement');
  const a = projection(doc.parts,true,epoch,left,right);
  const b = projection(series,false,epoch,left,right);
  clockCoverage(clock,b.first,b.end);
  need(a.selected.length === b.selected.length, 'session coverage');
  const hourly = Array.from({length:24},blank);
  // Slot 0 denotes the elapsed second ending at left+1. A session marks
  // active slots, then each usable trailing display report marks coverage.
  const state = new Uint8Array(DAY);
  let beforeRestart = 0, sameTick = 0, lastReport=null, common_reports=0;
  const owners = new Map(), shared = new Set();
  for (const [i,p] of a.selected.entries()) {
    const q = b.selected[i], report = common(p,q,right);
    lastReport=report;
    common_reports+=Math.min(p.reports.length,q.reports.length);
    if (!p.closed || !q.closed) need(report && report[0] >= right, 'missing common day endpoint');
    // A restart tail is known only when both snapshots include the
    // final report of a process already closed in at least one projection.
    const finalAtRestart = (p.closed || q.closed) && p.reports.length === q.reports.length;
    const clip = t => Math.max(0,Math.min(DAY,t-left));
    state.fill(1,clip(p.start),clip(p.stop));
    for (let j=1; j<p.reports.length; j++) {
      if (p.source.reports[j][1] !== null)
        state.fill(2,clip(p.reports[j-1][0]),clip(p.reports[j][0]));
    }
    // Count from the start of this process, even for a day beginning midway.
    let ordinal = 0;
    for (const [time,name] of p.events) {
      if (name === 'accepted') ordinal++;
      if (time <= left || time > right) continue;
      const h = hourly[Math.floor((time-left-1)/HOUR)];
      h[name === 'ERROR' ? 'errors' : name]++;
      if (name !== 'accepted') continue;
      if (owners.has(time) && owners.get(time) !== i) shared.add(time);
      owners.set(time,i);
      if (ordinal <= report[1]) h.supported++;
      else {
        if (finalAtRestart) beforeRestart++;
        if (time === report[0]) sameTick++;
      }
    }
  }
  for (const [i,code] of state.entries()) {
    const h = hourly[Math.floor(i/HOUR)];
    if (code === 0) h.gap_s++;
    if (code === 1) h.unpaired_s++;
  }
  const totals = blank();
  for (const h of hourly) for (const k of fields) totals[k] += h[k];
  const rate = n => Number(BigInt(n)*UNIT)/Number(DEN);
  return {seconds:DAY,scope:'fixed_day',...totals,unresolved:totals.accepted-totals.supported,
          unconfirmed_before_restart:beforeRestart, unconfirmed_in_final_report_second:sameTick,
          sessions:a.selected.length,common_reports,
          ...sensitivity(a,b,clock,epoch,left,right,lastReport),
          shared_seconds:shared.size,
          local_th:rate(totals.accepted), supported_th:rate(totals.supported),
          nominal_minimum:Number((400n*DEN+UNIT-1n)/UNIT), pool_verified:null,qualified:null,hourly};
}
function compare(result,expected) {
  for (const [key,value] of Object.entries(result)) {
    const v = expected[key];
    if (key === 'clock_status' || key === 'clock_sensitivity') {
      need(same(value,v), 'clock disagreement');
    } else if (key === 'hourly') {
      need(same(value,v), 'hourly disagreement');
    } else if (key === 'local_th' || key === 'supported_th') {
      need((typeof v === 'number' || v instanceof Number) &&
           Math.abs(Number(v)-value) <= 1e-8, 'rate disagreement');
    } else need(v === value, 'daily field disagreement');
  }
}
try {
  const args = process.argv.slice(2);
  need([5,6].includes(args.length), 'expected RELATIVE_GZ EPOCH SERIES CLOCK_STEPS ANCHOR [python.json]');
  const result = audit(read(args[0],true),decimal(args[1]),read(args[2]),read(args[3]),decimal(args[4]));
  if (args.length === 6) compare(result,read(args[5]));
  console.log(JSON.stringify(result));
} catch (e) {
  // Suppress filesystem paths, source fragments, raw values and stack traces.
  console.error(e instanceof Rejected ? e.message : 'invalid or unreadable input');
  process.exitCode = 1;
}
