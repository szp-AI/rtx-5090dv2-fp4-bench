'use strict';
// Lower service times are used only to bound the recorded workload. No extrapolation to other runs.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto'),z=require('node:zlib');
const OPS=510n*128n*64n*128n*65536n*2n,goal=3352n,PS=1000000000000;
const RATES=[0,1000,50000,100000,200000,300000],USEC=2_000_000;
const lower=ns=>Math.max(0,ns*999-USEC);
const pow=(n,dt)=>Number(OPS*BigInt(n))/dt;
const ceil=(a,b)=>Number((a+b-1n)/b);
function recalc(T,records){
  assert(Number.isSafeInteger(T)&&T>0&&T<=1900*PS);
  const n=records.length;assert(n>0&&n<=190000);
  // r = earliest delivery, p = minimum device time, d = latest finish.
  const end=new Array(n),start=new Array(n),sum=[0];
  for(let i=0;i<n;i++){
    const [r,p,d]=records[i];assert([r,p,d].every(Number.isSafeInteger)&&0<=r&&r<=d&&d<=T&&p>=0);
    start[i]=Math.max(r,i?start[i-1]+records[i-1][1]:0);
    sum.push(sum[i]+p);
  }
  for(let i=n-1;i>=0;i--){
    end[i]=Math.min(records[i][2],i===n-1?T:end[i+1]-records[i+1][1]);
    assert(start[i]+records[i][1]<=end[i],'no single-stream schedule');
  }
  const answer=[];
  for(const width of [100,125,150,200,250,500,1000,5000,10000,30000,60000,300000,600000,1800000]){
    const span=width*1e9;
    if(span>T)continue;
    let a=0,b=0,budget=0,tight=0;
    for(let j=0;j<n;j++){
      while(sum[j]-sum[a+1]>span)a++;
      budget=Math.max(budget,j+1-a);
      b=Math.max(b,a);
      while(start[j]-end[b]>span)b++;
      tight=Math.max(tight,j+1-b);
    }
    answer.push({width_ms:width,service:budget,local:tight,
        service_TOPS:pow(budget,span),local_TOPS:pow(tight,span),
        below_goal:OPS*BigInt(tight)<BigInt(span)*goal});
  }
  return {durations:answer,minimum_compute_ps:sum[n],kernel_only_upper_TOPS:sum[n]?pow(n,sum[n]):null,
          upper_bound:allWidths(sum)};
}
// Use an increasing stack of record prefix highs. Every admissible block of
// k >= 2 jobs has k-2 complete interior jobs. Both boundary jobs are credited in full.
function allWidths(sum){
  const n=sum.length-1;
  const delta=sum.map((v,i)=>goal*BigInt(v)-OPS*BigInt(i));
  const best=[];
  for(let i=1;i<n;i++)if(!best.length||delta[i]>delta[best.at(-1)])best.push(i);
  let k=1;
  for(let j=n-1;j>0&&best.length;j--){
     while(best.length&&delta[best.at(-1)]+2n*OPS>=delta[j]){
        const left=best.pop();
        if(left<=j)k=Math.max(k,j-left+2);
     }
  }
  return {most_credited_launches:k,maximum_goal_ns:ceil(BigInt(k)*OPS,goal*1000n)};
}
function project(rows,T){
  let upload=0;
  return rows.map(r=>{
    upload=Math.max(upload,Math.max(0,r[1]-1000000)*1000)+lower(r[7]);
    return [upload,lower(r[8]),Math.min(T,(r[4]+1000000)*1000-lower(r[9]))];
  });
}
function stress(rows,T){
  const out=[];
  for(const ppm of RATES){
    const prefix=[0];
    for(const r of rows){
       const c=ppm?Math.max(0,Math.floor(r[8]*(1000000-ppm)/1000)-USEC):r[8]*1000;
       prefix.push(prefix.at(-1)+c);
    }
    const subtotal=prefix.at(-1);assert(Number.isSafeInteger(subtotal));
    out.push({ppm,subtract_ns:ppm?2000:0,ps:subtotal,tops:subtotal?pow(rows.length,subtotal):null,...allWidths(prefix)});
  }
  return out;
}
function minuteBins(rows,T){
  const out=[];let k=0;
  for(let t=0;t<T;t+=60*PS){
    const z=Math.min(t+60*PS,T);let v=0;const first=k;
    while(k<rows.length&&rows[k][6]*1000<=z)v+=rows[k++][8];
    out.push([z-t,k-first,v]);
  }
  assert.equal(k,rows.length);return out;
}
function timing(meta,rows){
  const n=rows.length,T=meta.elapsed_ns*1000;
  assert(Number.isSafeInteger(T)&&T>0&&T<=1900*PS);
  assert(meta.complete===true&&meta.attempted_gpu===true&&['pilot','duration'].includes(meta.mode));
  assert.equal(meta.contract.tag,'q0');assert.equal(meta.contract.image,'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30');
  assert.equal(meta.format,'dv2-contiguous-1');
  assert.equal(meta.columns.join(' '),'packed_start encoded enqueued expected_ready received compared signed prep_ns kernel_ns read_ns');
  assert(n%16===0&&n===meta.score.shots&&meta.score.logical_ops===Number(OPS*BigInt(n))&&n>0);
  assert.equal(meta.score.words,n*4177920);assert.equal(meta.score.monotonic_ns,meta.elapsed_ns);
  assert(meta.flight===3&&meta.ring===6);
  assert(meta.mode==='duration'?T>=1800*PS:n<=4096);
  let ev=0,minimum=Infinity,maximum=0;
  for(let i=0;i<n;i++){
    const q=rows[i];
    assert(q.length===10&&q.every(v=>Number.isSafeInteger(v)&&v>=0&&v<=meta.elapsed_ns));
    const [a,b,c,d,e,f,g,u,v,w]=q;
    assert(a<b&&b<=c&&c<=d&&d<=e&&e<=f&&f<=g&&[u,v,w].every(s=>s>0&&s<1e9));
    if(i)assert(rows[i-1][3]<=a&&rows[i-1][5]<=e&&rows[i-1][6]<=g);
    if(i>=6)assert(a>=rows[i-6][6]);
    if(i>=3)assert(a>=rows[i-3][5]);
    assert(e>=rows[Math.min(i+2,n-1)][3]);
    ev+=v;minimum=Math.min(v,minimum);maximum=Math.max(v,maximum);
  }
  assert(rows.at(-1)[6]<=meta.before_join_ns&&meta.before_join_ns<=meta.after_join_ns&&meta.after_join_ns<=meta.elapsed_ns);
  assert.equal(meta.score.aggregate_event_ns,ev);
  const service=recalc(T,project(rows,T));
  const parts=minuteBins(rows,T);
  const full_TOPS=pow(n,T),event_TOPS=pow(n,ev*1000);
  assert(Math.abs(full_TOPS-meta.score.full_rate)<1e-8&&Math.abs(event_TOPS-meta.score.event_rate)<1e-8);
  const sens=stress(rows,T);
  assert.deepEqual(service.upper_bound,{most_credited_launches:sens[1].most_credited_launches,maximum_goal_ns:sens[1].maximum_goal_ns});
  return {mode:meta.mode,shots:n,ops:String(OPS*BigInt(n)),elapsed_ns:meta.elapsed_ns,event_ns:ev,
          full_TOPS,event_TOPS,words:4177920*n,required:ceil(BigInt(T)*goal,OPS),
          hits_rate:BigInt(n)*OPS>=BigInt(T)*goal,minimum,maximum,service,sensitivity:sens,
          minute_summary:parts,absolute_limit_claim:false,relative_timing_only:true};
}
function files(dir){
 const read=f=>fs.readFileSync(path.join(dir,f));
 const digest=b=>crypto.createHash('sha256').update(b).digest('hex');
 const meta=JSON.parse(z.gunzipSync(read('run.json.gz')));
 const raw=z.gunzipSync(read('times.json.gz'));
 assert.equal(digest(raw),meta.times_sha256);
 const receipt=read('receipts.bin');
 assert.equal(digest(receipt),meta.receipts_sha256);
 const rows=JSON.parse(raw);
 assert.equal(JSON.stringify(rows),raw.toString('ascii'));
 return timing(meta,rows);
}
module.exports={recalc,project,timing,allWidths,files};
if(require.main===module)console.log(JSON.stringify(files(process.argv[2])));
