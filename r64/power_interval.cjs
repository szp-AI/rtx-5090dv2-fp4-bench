'use strict';
// Direct midpoint integral plus all simultaneous timestamp perturbations.
// BigInt keeps sub-microsecond changes in very long measurements.
const fs=require('node:fs'),path=require('node:path'),gzip=require('node:zlib');
const ok=require('node:assert/strict');
const nat=x=>Number.isSafeInteger(x)&&x>=0;
const S=1000000000;
function power(x){
  const p=Math.round(x*1000);ok(p>0&&p<2000000&&p/1000===x);return p;
}
function fit(bounds,p,mJ,method) {
  // Twice the integral in mW ns at the midpoint. Accumulate two times
  // this value to allow odd widths without rounding.
  const mid=bounds.map(([a,b])=>BigInt(a)+BigInt(b));
  let area=0n,rad=0n,last=0n;
  for(let i=0;i<p.length;i++){
    const v=i===p.length-1?0n:BigInt(method==='right'?2*p[i+1]:p[i]+p[i+1]);
    if(v)area+=v*(mid[i+1]-mid[i]);
    const r=v>last?v-last:last-v;
    rad+=r*BigInt(bounds[i][1]-bounds[i][0]);
    last=v;
  }
  ok(area>rad&&mJ>0&&(area+rad)%2n===0n);
  const lo=(area-rad)/2n,hi=(area+rad)/2n,target=BigInt(mJ)*40000000000n;
  return {integral_twice_mW_ns:[String(lo),String(hi)],within_all:19n*hi<=target&&target<=21n*lo,
    within_some:19n*lo<=target&&target<=21n*hi};
}
function compare(z,t,u){
  ok(nat(t)&&nat(u)&&u>t&&Array.isArray(z)&&z.length>=2);
  let i=-1,j=-1,inner=[],last=null;
  for(let k=0;k<z.length;k++){
    const q=z[k];const a=q.e0_ns,b=q.e1_ns;
    ok([q.start_ns,a,b,q.sample_ns,q.C,q.flags,q.delta_mJ].every(nat));
    ok(q.limit===400&&q.enforced===400&&q.C<63&&!(q.flags&232));power(q.W);
    ok(q.start_ns<=a&&a<=b&&b<=q.sample_ns);
    if(last)ok(q.start_ns>last.sample_ns&&q.delta_mJ>=last.delta_mJ);
    if(b<=t)i=k;if(a>=u&&j<0)j=k;
    if(t<=a&&b<=u)inner.push(q.delta_mJ);
    last=q;
  }
  ok(i>=0&&j>=i+2&&inner.length);
  const s=z.slice(i,j+1),n=s.length-1,p=s.map(q=>power(q.W));
  const bounds=s.map((q,k)=>k>0&&k<n?[q.e1_ns,q.sample_ns]:[q.e0_ns,q.e1_ns]);
  let sep=Infinity,g=0,gp=0;
  for(let k=1;k<s.length;k++){
    sep=Math.min(sep,bounds[k][0]-bounds[k-1][1]);
    g=Math.max(g,s[k].e1_ns-s[k-1].e0_ns);
    gp=Math.max(gp,s[k].sample_ns-s[k-1].e1_ns);
  }
  ok(sep>0);
  const a=s[0],b=s[n],x=b.delta_mJ-a.delta_mJ,h=inner.at(-1)-inner[0];
  const lo=b.e0_ns-a.e1_ns,hi=b.e1_ns-a.e0_ns,e=u-t;
  ok(x>=h&&h>=0);
  const area={};for(const name of ['trapezoid','right'])area[name]=fit(bounds,p,x,name);
  const long=lo>=20*S&&e>=20*S&&g<=S&&gp<=S;
  const div=(m,t,up=false)=>Number((BigInt(m)*1000000000000n+BigInt(up?t-1:0))/BigInt(t));
  return {indices:[i,j],samples:n+1,bracket_ns:[lo,hi],wall_ns:e,outside_ns:hi-e,gap_ns:g,power_gap_ns:gp,
    endpoint_shift_ns:Math.max(a.sample_ns-a.e0_ns,b.sample_ns-b.e0_ns),min_separation_ns:sep,
    bracket_mJ:x,bracket_uW:[div(x,hi),div(x,lo,true)],inner_mJ:h,
    wall_uW_if_monotone:[div(h,e),div(x,e,true)],high_samples:p.filter(q=>q>400000).length,range_mW:[Math.min(...p),Math.max(...p)],
    methods:area,enough_coverage:long,consistent:long?Object.values(area).every(r=>r.within_all):null,external_meter:false,qualified:null};
}
function run(f){
  let d=JSON.parse(gzip.gunzipSync(fs.readFileSync(f)));if(Array.isArray(d))d=d[0];
  ok(d.complete===true);
  if(d.windows){ok(d.windows.length===4);return d.windows.map(w=>compare(d.samples,w.timed[0][0],w.timed.at(-1)[1]));}
  if(d.schema==='E2E-FP4-1'){
    ok(d.attempted_gpu===true&&['pilot','duration'].includes(d.mode));
    return [compare(d.samples,d.origin_ns,d.origin_ns+d.elapsed_ns)];
  }
  return [compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns)];
}
if(require.main===module) {
  const args=process.argv.slice(2);
  if(args[0]==='--test'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [z,t,u,v] of cases){
      let out=false;
      try{out=compare(z,t,u);}catch(e){if(e.code!=='ERR_ASSERTION')throw e;}
      ok.deepEqual(out,v);
    }
    console.log(cases.length,'power windows');
  } else {
    const files=args.length?args:['measured.json.gz','paired.json.gz','panel12.json.gz','panel24.json.gz'].map(name=>path.join(__dirname,name));
    console.log(JSON.stringify(files.map(run)));
  }
}
module.exports={compare,run};
