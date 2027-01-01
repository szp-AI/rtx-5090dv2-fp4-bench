'use strict';
// Independent reverse allocation, using capacities on compressed endpoints.
// Read only the operator-provided numerical journal.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {ledger}=require('./receipt_resolution.cjs');
const pub=fs.existsSync(path.join(__dirname,'submission_windows.cjs'))?__dirname:path.join(__dirname,'../public');
const {amount,collect}=require(path.join(pub,'submission_windows.cjs'));
const end=86400000,work=2n**53n,per=400000000000n;
const asc=(x,y)=>x-y,num=Number.isSafeInteger;
function allot(size,fixed,reply){
 a(num(size)&&size>0);
 const clip=x=>Math.max(0,Math.min(x,size));
 const points=new Set([0,size]);
 for(const [l,r]of fixed.concat(reply)){
    a(num(l)&&num(r)&&l<=r);points.add(clip(l));points.add(clip(r));
 }
 const grid=[...points].sort(asc);
 const idx=new Map(grid.map((x,i)=>[x,i]));
 const at=x=>idx.get(clip(x));
 const remaining=grid.slice(1).map((x,i)=>x-grid[i]);
 for(const [l,r]of fixed)remaining.fill(0,at(l),at(r));
 const reserved=size-remaining.reduce((p,q)=>p+q,0);
 let given=0;
 // Process requests in decreasing order of release. Fill the rightmost free cells.
 for(let [l,r,n]of reply.slice().sort((x,y)=>y[0]-x[0]||x[1]-y[1])){
   a(num(n)&&n>=0);
   const first=at(l);
   for(let j=at(r)-1;n&&j>=first;j--){
     const amount=Math.min(remaining[j],n);
     n-=amount;given+=amount;remaining[j]-=amount;
   }
 }
 a(given+reserved<=size);
 return [reserved,given]
}
function limits(jobs,ok,error,total=86400){
 a(jobs.every((s,j)=>num(s)&&s>0&&s<=total&&(!j||jobs[j-1]<=s))&&num(error)&&error>=0);
 a(ok.every(([t,ms])=>num(t)&&t>0&&t<=total&&num(ms)&&ms>=0));
 const out=[];
 let l=0;
 for(const u of [...jobs,total]){
    if(l<u){
      let bound=u*1000;
      for(const [t,d]of ok){
        const mid=t*1000-d;
        if(mid-l*1000>=(1+error)*1000)bound=Math.min(bound,mid+1000*(error+1));
      }
      out.push([l*1000,bound]);
    }
    l=u;
 }
 return out;
}
function one(procs,left){
 const day=86400,stop=left+day;
 const old=collect({parts:procs},left);
 const mask=new Uint8Array(day);
 const errors=[],ok=[],latency=[],jobs=[];
 let good=0,bad=0,count=0;
 for(const p of procs){
    for(let j=1;j<p.reports.length;j++){
       const [t,v]=p.reports[j],s=p.reports[j-1][0];
       if(v!==null&&s<stop&&t>left)mask.fill(1,Math.max(0,s-left),Math.min(t,stop)-left);
    }
    for(const s of p.jobs)if(left<s&&s<=stop)jobs.push(s-left);
    for(const [s,tag,d]of p.outcomes){
       if(s<=left||s>stop)continue;
       const t=s-left;
       if(['error','closed'].includes(tag)){errors.push(t);continue}
       a(num(d)&&d>=0);
       if(tag==='ok'){good+=d;ok.push([t,d])}
       else{a(['stale','invalid'].includes(tag));bad+=d;count++}
       latency.push([(t-1)*1000-d,(t+2)*1000,d]);
    }
 }
 a.equal(ok.length,old.confirmed);
 const missing=day-mask.reduce((s,t)=>s+t,0);
 const reserved=[];
 for(let i=0;i<day;i++)if(!mask[i])reserved.push([i*1000,(i+1)*1000]);
 let restart=0;
 for(const s of errors){
    const next=jobs.find(j=>j>s)??day;
    restart+=next+1-s;reserved.push([s*1000,(next+1)*1000]);
 }
 const scope={outcomes:[ok.length,count,errors.length],restart_credit_s:restart,ok_ms:good,other_ms:bad,
      day:[day,ok.length,count,0,null,null,0,missing,null,null,0]};
 const oldRule=amount(old,scope)[1];
 const baseline=(missing+restart)*1000+good+bad;
 const ranges=limits(jobs,ok,1);
 const base=(BigInt(ok.length)+BigInt(count))*work;
 function budget(d){
    return allot(end,reserved.concat(ranges.map(([x,y])=>[x,Math.min(y,x+d+1000)])),latency);
 }
 function total(d){const [x,y]=budget(d);return x+y}
 const target=Number((BigInt(end)*per-base+per-1n)/per);
 let lo=0,hi=63000;
 a(total(lo)<target&&total(hi)>=target);
 while(hi>lo+1){
    const m=Math.floor((lo+hi)/2);
    if(total(m)<target)lo=m;else hi=m;
 }
 const trials=[12240,15828,20000].map((t,j)=>{
    let earlier=baseline;
    for(let [i,v]of old.bounds[1].curve.entries())earlier+=v*Math.max(0,Math.min(1000,t+1000-1000*i));
    a(Math.abs(Number(base+BigInt(earlier)*per)/86400e12-oldRule.rates[j])<1e-7);
    return [t,earlier,...budget(t)]
 });
 return {confirmed:ok.length,other:count,jobs:jobs.length,errors:errors.length,missing_ms:missing*1000,
   restart_ms:restart*1000,reply_ms:good+bad,pair:old.pair,original_ms:baseline,
   distinct_ms:allot(end,reserved,latency),tests:trials,old_threshold_ms:oldRule.required_ms,
   threshold_ms:hi,boundary:[total(lo),total(hi)]};
}
function run(root){
 const {procs,first}=ledger(root);
 const rows=[0,1,2].map(i=>one(procs,first+86400*i));
 const result={schema:'pause-relaxation-1',timing_error_s:1,receipt:String(work),per_ms:Number(per),day_s:86400,rows,pool:null};
 a.deepEqual(result,JSON.parse(fs.readFileSync(path.join(__dirname,'pause_budget.json'))));
 console.log('Two schedules agree',rows.map(r=>[r.pair.jobs,r.pair.after_in_12s,r.threshold_ms]));
 return result;
}
if(require.main===module)run(process.argv[2]);
module.exports={limits,allot,one,run};
