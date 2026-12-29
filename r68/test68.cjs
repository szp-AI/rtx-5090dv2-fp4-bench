'use strict';
const ok=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const a=require('./exposure68.cjs'),b=require('./rail68.cjs');
const exposure=a.run(),rail=JSON.parse(fs.readFileSync(path.join(__dirname,'power68.json')));
let rejects=0;
function bad(f){ok.throws(f);rejects++;}
for(const item of a.sources) {
 const d=a.source(item),expected=a.inspect(d,item);
 const mutate=(source,k,x,fn)=>{
   let old=source[k];source[k]=x;
   try{bad(fn);}finally{source[k]=old;}
 };
 const replay=()=>a.inspect(d,item);
 for(let i=13;i<d.samples.length-2;i++){
    const s=d.samples[i];
    mutate(s,'start_ns',s.sample_ns+1,replay);
    mutate(s,'flags',8,replay);
    mutate(s,'enforced',399,replay);
 }
 for(let [j,q] of d.rows.entries()){
    mutate(d.checkpoints[13+2*j],1,999999,replay);
    mutate(q,'end_ns',q.begin_ns,replay);
 }
 ok.deepEqual(replay(),expected);
}
const crit=exposure.trials[3],gate=crit.sensitivity.xv32O3;
ok.deepEqual(crit.previous.map(p=>p.same.xv32O3.means[0].ppb),[-499574,839028]);
ok.equal(gate.two_sided_count,64);
ok.equal(exposure.trials[4].previous[1].same.xv32O3.means,null);
const tiny=(tag,index,wall_ns)=>({tag,index,wall_ns,event_ns:wall_ns,checked:wall_ns});
const s=a.contrast([tiny('q0',0,100),tiny('q0',1,200),tiny('q0',1,400),tiny('other',1,100),tiny('other',2,500)],'other');
ok.equal(s.means[0].ppb,2000000000);
ok.equal(s.divisor,2);
b.check(rail);
for(let flag of [0,4])for(let i=0;i<3;i++)for(let j=0;j<3;j++){
  let v=structuredClone(rail);v.intersection[flag][i][j]++;
  bad(()=>b.check(v));
}
let fake=Array.from({length:181},(_,i)=>[i,i*1e9+100,i*1e9+150,i*1e9+200,i*365000,
    400000,400000,365000,370000,365000,51,100,2600,13801,4,i*1e9+200]);
const rec=(t,rate)=>[t,rate,0,0,0,0,0,13801];
const sample=()=>b.analyze(fake,[{reports:[rec(1,1),rec(61,2),rec(121,3)]}],0n);
let x=sample();b.check(x);ok.equal(x.by_margin[0].cohorts[13801].all_flagged.reports,2);
fake[32][15]-=1500000000;
x=sample();b.check(x);ok.equal(x.by_margin[0].drop.step,1);
fake[32][15]-=3000000000;
bad(sample);
console.log('R68',rejects,'invalid cases rejected.');
