'use strict';
// Paired with r63/independent24.cjs, which checks the fixed eligibility and sensor rules.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto'),z=require('node:zlib');
const a=fs.readFileSync(process.argv[2]||path.join(__dirname,'panel24.json.gz'));
const d=JSON.parse(z.gunzipSync(a)),report=JSON.parse(fs.readFileSync(process.argv[3]||path.join(__dirname,'analysis24.json'),'utf8'));
assert.equal(report.receipt_sha256,crypto.createHash('sha256').update(a).digest('hex'));
assert.equal(d.pick,report.pick);
for(const k of Object.keys(d.device_capacity)){
  const b=d.device_capacity[k];assert(k==='q0'? b<=3:b===1);
}
const close=(x,y)=>assert(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<1e-9);
for(const timer of ['event_ns','wall_ns']){
 const q=report.comparisons[timer],part={},split={};
 for(const x of d.rows){
   if(x.phase!=='screen'&&x.phase!=='holdout')continue;
   const k=x.phase+'/'+x.tag;
   part[k]||=[0,0,0];
   part[k][0]+=x.count;part[k][1]+=x[timer];part[k][2]+=x.checked_ns-x.include_start;
   if(x.phase==='holdout'){
      split[x.index]||=[0n,0n];split[x.index][Number(x.tag===d.pick)]+=BigInt(x[timer]);
   }
 }
 assert.equal(Object.keys(part).length,15);
 for(const [id,[n,a,b]] of Object.entries(part)){
   const [phase,k]=id.split('/');
   const t=(phase==='screen'?q.screen:q.totals)[k];
   assert.deepEqual([t.launches,t.ns,t.with_checks_ns],[n,a,b]);
   assert.equal(n,phase==='screen'?16:256);
   close(t.tops,n*70093866270720/(1000*a));
   close(t.including_checks,n*70093866270720/(1000*b));
 }
 assert.equal(q.by_input.length,8);
 for(let i=3;i<=10;i++){
   const g=q.by_input[i-3],[b,c]=split[i];
   assert.equal(g.index,i);assert.equal(g.wins,b>c);assert.equal(g.gain,b*25000n>c*25561n);
   close(g.ratio,Number(b)/Number(c));
 }
}
console.log('Twelve candidates, original control, eight same-input comparisons, two timers checked.');
