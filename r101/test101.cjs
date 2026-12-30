'use strict';
// Input is only a deterministic, explicitly marked, in-memory test fixture.
const fs=require('node:fs'),ok=require('node:assert/strict'),z=require('node:zlib'),c=require('node:crypto');
const {assess}=require('./check101.cjs');
const [encoded,j]=JSON.parse(fs.readFileSync(0,'utf8'));
const b=Buffer.from(encoded,'base64'),d=JSON.parse(z.gunzipSync(b));
ok.equal(d.fixture,true);
ok.throws(()=>assess(b,j));
assess(b,j,true);
let count=1;
function alter(r,k,v,trace=true){
 const old=r[k];ok(Object.hasOwn(r,k));r[k]=v;
 try{
   if(trace){
     const changed=z.gzipSync(Buffer.from(JSON.stringify(d)),{level:1});
     const doc={...j,source_sha256:c.createHash('sha256').update(changed).digest('hex')};
     ok.throws(()=>assess(changed,doc,true));
   }else ok.throws(()=>assess(b,j,true));
   count++;
 }finally{r[k]=old}
}
for(const i of [0,7,8,23,24,87,88,375,376,2135,2136,2231]){
 const r=d.rows[i];
 for(const [k,v] of Object.entries({slot:999,index:true,errors:1,boundaries:1,grid:0,words:1,tag:'unknown',
     checked_ns:r.end_ns,submit_ns:0,wall_ns:0,inside_ns:1,event_ns:0,phase:'late'}))alter(r,k,v);
}
for(const i of [0,1,286,287,288,289,1409,1727]){
 const x=d.draws[i],t=88+352*Math.floor(i/288)+i%288;
 alter(x,0,d.rows[t-1].checked_ns);
 alter(x,1,1-x[1]);alter(x,1,true);alter(x,2,d.rows[t].include_start);
}
for(const g of d.groups){
 alter(g,'passes',2);alter(g,'dropped',1);alter(g,'manual',1);alter(g.raw[2],'name',g.raw[1].name);
 alter(g.raw[4].counters,2,2139095039);alter(g.event_ns,1,1);
}
for(const [r,k,v] of [[d,'validation','e30='],[d.proof_capacity,'s04',4],[d,'verified_inputs',17],[d,'complete',1],[d,'after_release',false],[d,'plan','old'],
  [d.device_capacity,'s04',2],[d.samples[22],'C',63],[d.samples[13],'limit',390],[d.samples[13],'compute',2],
  [d.client_checks[5],1,0],[d.checkpoints[800],0,0],[d.paired_queries[8],1,2],[d,'fixture',false]])alter(r,k,v);
for(const [r,k,v] of [[j.validation,'words',0],[j,'words',0],[j,'range_count',0],[j,'timing_usable',false],[j,'exact_tensor_count',1],
 [j,'causal_interpretation',true],[j,'independent_randomness_verified',true],[j,'continuous_verdict',true],
 [j.results,'candidates',[]],[j.results.evidence.s08,'common',[3]],[j.results.comparisons.s08_q0.wall_ns,'hits',94],
 [j.coverage,'samples',0],[j.coverage,'bracket_W',401],[j.coverage,'peak_temp',60],[j.dual,'polls',0],
 [j.counters.s08.counts,'W',99]])alter(r,k,v,false);
console.log('R101 rejected cases including mislabeled fixture',count);
