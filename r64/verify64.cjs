'use strict';
// Requires Node 24. No child process, network, profiling libraries, or device.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),z=require('node:zlib');
const raw=k=>fs.readFileSync(path.join(__dirname,k)),read=k=>JSON.parse(raw(k)),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r61'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const publicFiles=new Set(['SHA256SUMS']);
for(const line of String(raw('SHA256SUMS')).trimEnd().split('\n')){
 const [sum,k]=line.split('  ');assert.equal(path.basename(k),k);
 assert(!publicFiles.has(k));publicFiles.add(k);assert.equal(sha(raw(k)),sum);
}
assert.deepEqual(fs.readdirSync(__dirname,{withFileTypes:true}).filter(x=>x.isFile()).map(x=>x.name).sort(),[...publicFiles].sort());
const cross=require('./independent.cjs'),energy=require('./power_interval.cjs'),times=require('./timing_window.cjs');
const ledger=require('./overview.cjs'),envelopes=require('./envelope.cjs');
const a=read('analysis.json'),first=raw('measured.json.gz'),second=raw('paired.json.gz');
const body=b=>JSON.parse(z.gunzipSync(b)),m=body(first),b=body(second);
assert.equal(sha(first),a.evidence_sha256);assert.equal(sha(second),a.paired_sha256);
assert(!cross.verify(m,a).heldout);assert(!cross.linked(m,sha(first),b,a).paired);
assert.deepEqual({screen:times.phase(m,20),balance:times.phase(b,2)},read('timing.json'));
const files=['measured','paired','panel12','panel24'].map(k=>path.join(__dirname,k+'.json.gz'));
assert.deepEqual(files.map(x=>energy.run(x)),read('electrical.json'));
const x=ledger.build();assert.deepEqual(x,read('overview.json'));
const d=cross.day(read('day.json')),p=cross.periods(read('periods.json')),h=envelopes.check(read('envelope.json'));
assert.equal(d.accepted,2634);assert.equal(d.supported,2633);assert.equal(h.peak,2717);assert.equal(h.windows,202243);
assert.deepEqual([h.count_met,p.closed,p.missing_inside,p.after_end,p.valid,p.partial_seconds],[0,false,0,12246,40,354]);
const q=read('envelope.json');assert.deepEqual(q.pairs.primary,[d.supported,d.accepted-d.supported]);
for(const k of [12,24]){
 const file=read('analysis'+k+'.json'),receipt=body(raw('panel'+k+'.json.gz'));
 assert.equal(file.pick,receipt.pick);assert.equal(file.signal,false);assert.equal(file.eligible,true);
 const r=k===12?'r62':'r63';
 const plan=JSON.parse(fs.readFileSync(path.join(root,r,k===12?'targets.json':'targets24.json')));
 for(const [tag,arm] of Object.entries(plan.arms)){
    const real=ledger.capacity(arm,receipt.device_capacity[tag]);
    assert.deepEqual(real,x.trials[k===12?2:3].caps[tag]);
    for(let u=real.upper+1;u*arm.nt<=1536;u++)assert.throws(()=>ledger.capacity(arm,u));
 }
}
const attempts=[r=>r.hours[0].supported++,r=>r.hours[0].clock_excluded=2,r=>r.hours.pop()];
for(const f of attempts){const o=read('day.json');f(o);assert.throws(()=>cross.day(o))}
for(const f of [o=>o.histogram[0][2]++,o=>o.pairs.latest[0]=-1,o=>o.histogram.reverse(),o=>o.settled=true]){
 const obj=read('envelope.json');f(obj);assert.throws(()=>envelopes.check(obj));
}
for(const f of [o=>o.last_index=84600,o=>o.partial_span=null,o=>o.partial_span[0]++,
           o=>o.half_hours[40][1]=o.partial_span,o=>o.observations[0]++,
           o=>o.half_hours[46][0][0]++,o=>o.planned_index=o.last_index]){
 const obj=read('periods.json');f(obj.power);assert.throws(()=>cross.periods(obj));
}
console.log(JSON.stringify({files:publicFiles.size,words:x.words,windows:h.windows,supported:d.supported,
    first40:p.valid,closed:p.closed,tail:p.partial_seconds}));
