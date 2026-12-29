'use strict';
// Independent whole-second scan and counter reconciliation. Offline only.
const fs = require('node:fs'), gz = require('node:zlib'), assert = require('node:assert/strict');
const bytes = p => p.endsWith('.gz') ? gz.gunzipSync(fs.readFileSync(p)) : fs.readFileSync(p);
const json = p => JSON.parse(bytes(p));
const source=require('./prl_source.cjs');
const unit = 1n<<53n, D=86400, goal=400000000000000n*BigInt(D);
const need = Number((goal+unit-1n)/unit);
const near = (a,b) => assert(Number.isFinite(a)&&Math.abs(a-b)<1e-8);
const rate = (a,s) => Number(BigInt(a)*unit)/s/1e12;
function replay(data,report){
  const sealed=source.checked(data,data.binding.epoch);
  assert.deepEqual(report.time_plan,sealed.plan);assert.equal(report.source_hash,sealed.hash);
  assert([sealed.plan.fixed,sealed.plan.additional].includes(report.fixed.left));
  assert.equal(need,3837); assert.equal(report.day_minimum,need);
  assert.equal(data.unit,Number(unit)); assert.equal(data.schema,'peakminer-numeric-1');
  const parts=data.parts, L=parts[0].reports[0][0], R=parts.at(-1).reports.at(-1)[0];
  assert.equal(report.first,L); assert.equal(report.last,R);
  assert.equal(report.sessions,parts.length);
  assert(R>=L+D && R<60*D);
  const A=new Int32Array(R+1), B=new Int32Array(R+1), C=new Int32Array(R+1);
  let last=0, checks=0;
  for(const p of parts){
    assert(p.first>=last && p.last>=p.first);
    last=p.last; assert(p.jobs.length);
    if(!p.reports.length)assert(!p.outcomes.length);
    const ok=[], invalid=[];
    let t0=p.first;
    for(const [t,k,lat] of p.outcomes){
      assert(t>=t0 && t<=p.last); t0=t;
      if(k==='ok'){assert(Number.isInteger(lat)&&lat>=0);ok.push(t); if(t<=R)A[t]++}
      else if(k==='invalid'){invalid.push(t);if(t<=R)C[t]++}
      else if(k==='stale'){if(t<=R)B[t]++}
      else assert(['closed','error'].includes(k));
    }
    let prior;
    for(const row of p.reports){
      assert(row.length===10 && row[0]>=p.first && row[0]<=p.last);
      if(prior)assert(row[0]>prior[0] && row[0]-prior[0]<=70);
      prior=row;
      for(const [v,n] of [[ok,row[2]],[invalid,row[3]]]){
        assert(n>=0 && n<=v.length && (n===0||v[n-1]<=row[0]) && (n===v.length||v[n]>=row[0]));
      }
      checks++;
    }
  }
  const tails=new Int32Array(R+1);
  for(const t of sealed.tail)if(t<=R)tails[t]++;
  for(let t=1;t<=R;t++){A[t]+=A[t-1];B[t]+=B[t-1];C[t]+=C[t-1];tails[t]+=tails[t-1]}
  const verify = x=>{
    const l=x.left,r=x.right;
    assert(l>=L && r<=R && r>l);
    assert.equal(x.seconds,r-l); assert.equal(A[r]-A[l],x.accepted);
    assert.equal(tails[r]-tails[l],x.unconfirmed);
    assert.equal(x.accepted-x.unconfirmed,x.confirmed);near(x.confirmed_th,rate(x.confirmed,r-l));
    if('verified_local_day' in x){
      assert.equal(x.verified_local_day,r-l===D&&x.confirmed>=need);
      assert.equal(x.await_tail_confirmation,r-l===D&&x.confirmed<need&&x.accepted>=need)
    }
    assert.equal(B[r]-B[l],x.stale); assert.equal(C[r]-C[l],x.invalid);
    near(x.accepted_th,rate(x.accepted,r-l));
    near(x.including_all_th,rate(x.accepted+x.stale+x.invalid,r-l));
    let cover=0,area=0;
    for(const p of parts){
      let prior;
      for(const q of p.reports){
        if(prior && q[1]!==null){
          let dt=Math.max(0,Math.min(r,q[0])-Math.max(l,prior[0]));
          cover+=dt;area+=dt*q[1];
        }
        prior=q;
      }
    }
    assert.equal(cover,x.meter_seconds);assert.equal(area,x.area_tenths);
    if(cover)near(x.display_th,area/(10*cover));
  };
  for(const x of [report.fixed,report.all_history,report.latest,...report.hourly,...report.disjoint])verify(x);
  assert.equal(report.fixed_complete,report.fixed.seconds===D);
  assert.equal(report.fixed.verified_local_day,report.fixed_complete&&report.fixed.confirmed>=need);
  const bins={};
  for(const [key,g] of Object.entries(report.series)){
    const ps=parts.filter(p=>key==='pooled'||p.version===key);
    const l=ps[0].reports[0][0], r=ps.at(-1).reports.at(-1)[0];
    let hi=-1, lo=1e9, pass=0, end=-1;
    const v=[];
    for(let t=l+D;t<=r;t++){
      const n=A[t]-A[t-D];v.push(n);
      if(n>hi){hi=n;end=t}
      lo=Math.min(lo,n); pass+=Number(BigInt(n)*unit>=goal);
    }
    v.sort((x,y)=>x-y);
    const record={span_s:r-l,windows:v.length,maximum:hi,minimum:lo,median:v[Math.floor((v.length-1)/2)],best_end:end,pass_count:pass};
    for(const [k,n] of Object.entries(record))assert.equal(n,g.distribution[k]);
    near(g.distribution.maximum_th,rate(hi,D));
    let arr=[],best=-1,first_end=0,wins=0;
    for(let t=l+D;t<=r;t++){
      const n=(A[t]-tails[t])-(A[t-D]-tails[t-D]);arr.push(n);
      if(n>best){best=n;first_end=t}if(n>=need)wins++;
    }
    arr.sort((a,b)=>a-b);
    const record2={windows:arr.length,minimum:arr[0],maximum:best,best_end:first_end,
       median:arr[Math.floor((arr.length-1)/2)],pass_count:wins,span_s:r-l};
    for(let [k,n] of Object.entries(record2))assert.equal(n,g.confirmed_distribution[k]);
    near(g.confirmed_distribution.maximum_th,rate(best,D));
    assert.equal(g.peak.right,end);assert.equal(g.peak.left,end-D);
    verify(g.peak);verify(g.whole);
    bins[key]=[v.length,hi,pass];
  }
  return {hardware_reports:checks,groups:bins,receipts:report.fixed.accepted};
}
const csv = name => bytes(name).toString('ascii').trimEnd().split(/\r?\n/).slice(1).map(l=>l.split(','));
function pairs(data, report, start, trace, power, method){
  const sealed=source.checked(data,start);
  assert.deepEqual(report.plan,sealed.plan);assert.equal(report.source_hash,sealed.hash);
  const seq=csv(trace).filter(r=>r[4]==='1');
  const times=seq.map(r=>BigInt(r[3])/1000000000n-start);
  const fits=data.parts.filter(s=>times.every(t=>BigInt(s.first)<=t&&t<=BigInt(s.last)+2n));
  assert.equal(fits.length,1,'API trace must belong to exactly one process');
  const p=fits[0];
  const ok=p.outcomes.filter(r=>r[1]==='ok').map(q=>BigInt(q[0])+start);
  let misses=0,exc=0,pre=0,post=0,violation=0,u=0,v=0;
  const seen=new Set(['0,0']), invalid=[];
  for(const [t,k] of p.outcomes){
    if(k==='ok')u++;
    else if(k==='invalid'){v++;invalid.push(BigInt(t)+start)}
    else continue;
    seen.add([u,v].join(','));
  }
  for(const r of seq){
    assert.equal(BigInt(r[9]),unit);
    let a=BigInt(r[3])/1000000000n, b=(BigInt(r[3])+BigInt(r[2])-BigInt(r[1]))/1000000000n;
    let n=Number(r[6]),m=Number(r[7]);
    assert(n>0&&seen.has([r[6],r[7]].join(',')),'API incompatible prefix');
    violation+=Number((m>0&&invalid[m-1]>b)||(m<invalid.length&&invalid[m]<a));
    misses+=Number(ok[n-1]!==BigInt(r[20]));
    const cut=t=>{let i=0,j=ok.length;while(i<j){let k=(i+j)>>1;if(ok[k]>=t)j=k;else i=k+1}return i};
    pre=cut(a);post=cut(b+1n);
    exc+=Number(n<pre||n>post);
  }
  assert.equal(violation,report.match.invalid_disagreement);
  assert.equal(misses,report.match.last_share_differences);
  assert.equal(exc,report.match.counter_outside_request_second);
  const a=seq[0],b=seq.at(-1);
  assert.equal(report.valid,seq.length);
  const ns=BigInt(b[1])-BigInt(a[1]), n=BigInt(b[6])-BigInt(a[6]);
  assert.equal(report.accepted_delta,Number(n));assert.equal(report.monotonic_ns,Number(ns));
  near(report.effective_th,Number(n*unit)/Number(ns)/1e3);
  assert(power&&method,'power trace and method are required for a paired audit');
  const energy=require('./prl_join.cjs').check(report.power_pair,trace,power,method,report.power_capture);
  return {trace:seq.length,misses,exc,energy};
}
if(require.main===module){
  const [src,summary,epoch,api,overlap,power,method]=process.argv.slice(2);
  const d=source.src(src);
  console.log(replay(d,json(summary)));
  if(api)console.log(pairs(d,json(overlap),BigInt(epoch),api,power,method));
}
module.exports={replay,pairs};
