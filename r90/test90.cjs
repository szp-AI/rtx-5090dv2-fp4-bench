'use strict';
const assert=require('node:assert/strict'),z=require('./check90.cjs');
const fs=require('node:fs'),path=require('node:path');
let seed=772191;
function draw(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n}
let cases=0;
for(let k=0;k<720;k++){
  const n=1+draw(271),m=draw(18);
  const ts=Array.from({length:m},()=>draw(n+3)-1);
  const c=z.prefix(ts,n),start=draw(n);
  for(let stop=start;stop<=n;stop++){
    assert.equal(c[stop]-c[start],ts.filter(t=>t>start&&t<=stop).length);
  }
  let best=0;
  for(let i=start;i<n;i++)for(let j=i+best+1;j<=n;j++){
    if(BigInt(c[j]-c[i])*(1n<<53n)>=400000000000000n*BigInt(j-i))best=j-i;
  }
  assert.equal(z.longest(c,start,n),best);
  cases++;
}
const raw=fs.readFileSync(path.join(__dirname,'aggregate90.json'));
let mutations=0;
for(const mutate of [
 d=>d.hist.first.confirmed[1][0]++,
 d=>d.hist.earlier.confirmed[0]--,
 d=>d.hist.common.accepted[1].push(0),
 d=>d.spans.whole.rows.at(-1)[1]--,
 d=>d.intervals.fixed[2]++,
 d=>d.intervals.observation[5]++,
 d=>d.intervals.last[8]++,
 d=>d.independent_settlement=true,
 d=>d.full_history_watts=400,
 d=>d.spans.whole.longest++,
 d=>d.hist.old_version.all_replies[1][0]--,
 d=>d.hist.earlier.confirmed[1][0]=false,
 d=>d.intervals.added[0]=-1,
]){
  let d=JSON.parse(raw);mutate(d);
  assert.throws(()=>z.publicCheck(d));mutations++;
}
console.log('Random small ledgers',cases,'public faults rejected',mutations);
if(process.argv.length===3){
  const b=require('node:zlib').gunzipSync(fs.readFileSync(process.argv[2]),{maxOutputLength:5000000});
  const v=JSON.parse(b);z.validate(v);
  let faults=0;
  for(const change of [
   p=>p[1].events.splice(534,1),
   p=>p[1].events[534][0]--,
   p=>p[1].events[534][1]=1,
   p=>p[1].events[534][1]=2,
   p=>p[0].reports[0][2]++,
   p=>p[0].reports[0][3]++,
   p=>p[2].reports[0][4]++,
   p=>p[3].reports[0][5]=-1,
   p=>p[4].jobs=false,
   p=>p[52].v='v2.24.0',
   p=>p[54].a++,
   p=>p[53].z--,
   p=>p[54].reports.at(-1)[0]=755666,
   p=>p.splice(0,1),
  ]){
    let q=JSON.parse(b);change(q.parts);
    assert.throws(()=>z.validate(q));faults++;
  }
  console.log('Private structural faults rejected',faults);
}else assert.equal(process.argv.length,2);
