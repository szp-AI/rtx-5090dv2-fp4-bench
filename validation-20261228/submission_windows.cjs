'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const read=name=>JSON.parse(fs.readFileSync(path.join(__dirname,name+'.json')));
const errors=[0,1,2,4],trials=[12240,15828,20000];
const number=x=>Number.isSafeInteger(x)&&x>=0;
function cap(jobs,paid,length,extra) {
  // Map every paid item to the segment just before its integer second.
  const owner=new Int32Array(length+1);
  for(const x of jobs){assert(number(x)&&x>0&&x<=length);owner[x]++}
  let rank=0;
  for(let t=0;t<=length;t++){const m=owner[t];owner[t]=rank;rank+=m}
  const starts=[0,...jobs];
  const stops=[...jobs,length];
  let reduced=0;
  for(let i=0;i<jobs.length;i++)assert(starts[i]<=stops[i]);
  const upper=stops.slice();
  for(const [stamp,d] of paid){
    assert(number(stamp)&&number(d)&&stamp<=length&&stamp>0);
    const i=owner[stamp],begin=starts[i];
    const lower=stamp*1000-d-extra*1000;
    if(lower>=1000*(begin+1)) {
      const latest=(stamp+1+extra)*1000-d;
      upper[i]=Math.min(upper[i],Math.ceil(latest/1000));
    }
  }
  const curve=Array(64).fill(0);
  let remaining_s=0;
  for(let i=0;i<starts.length;i++){
    const s=upper[i]-starts[i];
    assert(s>=0);
    remaining_s+=s;reduced+=Number(upper[i]<stops[i]);
    for(let j=0;j<Math.min(s,64);j++)curve[j]++;
  }
  return {reduced,remaining_s,curve};
}
function selected(p){
  let count=p.reports.length?p.reports.at(-1)[2]:0;
  const items=p.outcomes.filter(x=>x[1]==='ok');
  assert(number(count)&&count<=items.length);
  return items.slice(0,count);
}
function paired(parts,left,right){
  const q={jobs:0,seconds:0,before:0,after:0,after_in_12s:0,jobs_with_submit:0,both:0,neither:0,more:0,less:0};
  for(const p of parts){
    const a=Math.max(left,p.first),b=Math.min(right,p.last);
    if(b-a<40)continue;
    const active=new Map(),bySecond=new Map();
    for(const k of p.jobs)active.set(k,(active.get(k)||0)+1);
    for(const [t,,delay] of selected(p)){
      if(!bySecond.has(t))bySecond.set(t,[]);
      bySecond.get(t).push(delay);
    }
    for(const k of p.jobs){
      if(k-20<a||k+20>b)continue;
      let num=0;
      for(let j=k-20;j<=k+20;j++)num+=active.get(j)||0;
      if(num!==1)continue;
      let past=0,future=0,within=0;
      for(let i=4;i<=9;i++){
        past+=(bySecond.get(k-i-1)||[]).length;
        const hit=bySecond.get(k+i)||[];
        future+=hit.length;
        for(const d of hit){
           const age=i*1000-d;
           within+=Number(age>2000&&age<=10000);
        }
      }
      q.jobs++;q.seconds+=6;q.before+=past;q.after+=future;
      q.after_in_12s+=within;q.jobs_with_submit+=Number(within>0);
      q.both+=Number(past>0&&future>0);q.neither+=Number(!past&&!future);
      q.more+=Number(future>past);q.less+=Number(future<past);
    }
  }
  return q;
}
function collect(source,start){
  const jobs=[],receipts=[],end=start+86400;
  for(const p of source.parts){
    for(const t of p.jobs)if(start<t&&t<=end)jobs.push(t-start);
    for(const [t,,d]of selected(p))if(start<t&&t<=end)receipts.push([t-start,d]);
  }
  jobs.sort((a,b)=>a-b);
  const bounds=Object.fromEntries(errors.map(e=>[e,cap(jobs,receipts,86400,e)]));
  return {confirmed:receipts.length,pair:paired(source.parts,start,end),bounds};
}
function amount(day,part) {
  const paid=BigInt(part.outcomes[0]+part.outcomes[1])*(2n**53n);
  const baseline=(part.restart_credit_s+part.day[6]+part.day[7])*1000+part.ok_ms+part.other_ms;
  const target=400n*86400n*10n**12n;
  assert.equal(day.confirmed,part.day[1]-part.day[10]);
  const out={};
  for(const e of errors){
    const c=day.bounds[e].curve;
    function numerator(t) {
      const range=t+1000;
      let sum=baseline;
      for(let k=0;k<c.length;k++)sum+=Math.max(0,Math.min(1000,range-1000*k))*c[k];
      return paid+BigInt(sum)*400000000000n;
    }
    let l=-1,r=63001;
    while(r-l>1){
      const trial=(l+r)>>1;
      if(numerator(trial)<target)l=trial;else r=trial;
    }
    out[e]={required_ms:r===63001?null:r,rates:trials.map(t=>Number(numerator(t))/86400e12)};
  }
  return out;
}
function source(raw){
  const left=read('production_days').plan.fixed,basis=read('prl_headroom');
  let fixed=collect(raw,left);
  let rest=[];
  for(let i=0;i<basis.disjoint_unordered.length;i++){
    const t=left-i*86400,part=collect(raw,t);
    const ok=raw.parts.reduce((v,p)=>v+p.outcomes.filter(row=>row[1]==='ok'&&row[0]>t&&row[0]<=t+86400).length,0);
    rest.push([ok,part]);
  }
  rest.sort((a,b)=>a[0]-b[0]);
  assert(rest.every(([n],i)=>n===basis.disjoint_unordered[i].day[1]&&(!i||n>rest[i-1][0])));
  return {fixed,disjoint:rest.map(v=>v[1])};
}
if(require.main===module) {
  const arg=process.argv[2];
  if(arg==='--fixtures'){
    const {cases,groups}=JSON.parse(fs.readFileSync(0));
    for(const [job,reply,span,error,result] of cases)assert.deepEqual(cap(job,reply,span,error),result);
    for(const [parts,left,right,result] of groups)assert.deepEqual(paired(parts,left,right),result);
    console.log('Window censoring',cases.length,'paired timing',groups.length);
  } else {
    const test=read('submission_windows'),original=read('prl_headroom');
    assert.equal(test.earned,null);
    if(arg){
       const x=source(JSON.parse(z.gunzipSync(fs.readFileSync(arg))));
       assert.deepEqual(x.fixed,test.fixed);assert.deepEqual(x.disjoint,test.disjoint);
    }
    console.log('Confirmed',test.fixed.confirmed,'bands',test.fixed.pair,'fixed',amount(test.fixed,original.fixed));
    const days=test.disjoint.map((d,i)=>amount(d,original.disjoint_unordered[i]));
    console.log('Best of',days.length,trials.map((_,i)=>Math.max(...days.map(s=>s[1].rates[i]))));
  }
}
module.exports={cap,paired,collect,source,amount};
