'use strict';
// Independently certify duration maxima by suffix inequalities. For fixed
// lengths sweep all admissible start intervals on an endpoint lattice.
const fs=require('node:fs'),p=require('node:path'),gz=require('node:zlib'),assert=require('node:assert/strict');
const read=x=>{
  const buf=fs.readFileSync(p.join(__dirname,x));
  return JSON.parse(x.endsWith('.gz')?gz.gunzipSync(buf):buf);
};
const ref=read('analysis.json'),series=read('../r57/fp4.json.gz');
const cases=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const plan=read('../r46/matrices/index.json');
assert.deepEqual(ref.pads,[0,32,1024]);assert.deepEqual(ref.widths,[500000,1000000,1500000,2000000]);
const scale=32*3352000,cmp=(a,b)=>a-b;
function warp(r){
  const g=[];
  for(const leaf of plan[r].parts){
    assert(/^observed-\d\d-\d\.json\.gz$/.test(leaf));
    const q=read('../r46/matrices/'+leaf).find(x=>x.run===r);
    assert.equal(q.first,g.length/8);
    g.push(...q.data.flat());
  }
  return g;
}
function suffix(times,unit){
  const z=new Float64Array(times.length+1);
  z[times.length]=Infinity;
  for(let i=times.length-1;i>=0;i--){
    const x=times[i]*scale-(i+1)*unit;
    assert(Number.isSafeInteger(x));
    z[i]=Math.min(z[i+1],x);
  }
  return z;
}
function peak(freq){
  let x=0,best=0;
  for(const y of freq){x+=y;best=Math.max(best,x)}
  assert.equal(x,0);
  return best;
}
let lastResort=0;
function certify(grid,unit,r){
  const N=grid.length*128,pad=r.pad_ns/32;
  const S=new Int32Array(N),E=new Int32Array(N);
  let j=0;
  for(const row of grid){
    assert.equal(row.length,129);
    let t=row[0];
    for(let i=1;i<=128;i++){
      S[j]=t;t+=row[i];E[j]=t+2*pad;
      assert(Number.isInteger(t) && t<1e6 && E[j]>S[j]);j++;
    }
  }
  const A=S.slice().sort(),B=E.slice().sort(),hi=B[N-1];
  for(let k=0;k<4;k++){
    const d=ref.widths[k]/32;
    const closed=new Int32Array(hi+d+2),open=new Int32Array(hi+d+2);
    for(let i=0;i<N;i++){
      // At an integer x a complete segment contributes on [E-d,S].
      if(E[i]-S[i]<=d){closed[E[i]]++;closed[S[i]+d+1]--}
      // For overlap consider x+1/2 in the open interval (S-d,E).
      open[S[i]]++;open[E[i]+d]--;
    }
    assert.equal(peak(closed),r.contained[k]);
    assert.equal(peak(open),r.touched[k]);
  }
  const l=r.lower_segments,u=r.upper_segments;
  assert(0<l && l<=u && u<=N);
  // Test the two witnesses directly, without a sweep.
  const a=r.left_ns/32+pad,b=r.left_limit_ns/32+pad;
  let full=0,touched=0;
  for(let i=0;i<N;i++){
    if(S[i]>=a && (E[i]-a)*scale<=l*unit)full++;
    if(E[i]>=b && (S[i]-b)*scale<u*unit)touched++;
  }
  assert.equal(full,l);assert.equal(touched,u);
  // At a start just before B[i], p>u touched would require
  // A[i+p-1]*scale - (i+p)*unit < B[i]*scale - i*unit.
  const C=suffix(A,unit),F=suffix(B,unit);
  for(let i=0;i+u<N;i++){
    if(i && B[i]===B[i-1])continue;
    assert(C[i+u]>=B[i]*scale-i*unit);
  }
  // For a larger full certificate at x, only segments starting before x
  // and ending after x+(l+1)*unit/scale might have been subtracted twice.
  const extra=new Int32Array(hi+2);
  for(let i=0;i<N;i++){
    const end=Math.ceil((E[i]*scale-(l+1)*unit)/scale);
    if(S[i]+1<end){extra[S[i]+1]++;extra[end]--}
  }
  for(let i=1;i<extra.length;i++)extra[i]+=extra[i-1];
  for(let i=0;i+l<N;i++){
    if(i && A[i]===A[i-1])continue;
    const x=A[i],dropped=i-extra[x];
    assert(dropped>=0);
    if(F[dropped+l]>x*scale-dropped*unit)continue;
    // If the relaxation is inconclusive, enumerate the actual eligible ends.
    lastResort++;
    const times=[];
    for(let k=0;k<N;k++)if(S[k]>=x)times.push(E[k]);
    times.sort(cmp);
    for(let k=l;k<times.length;k++)assert((times[k]-x)*scale>(k+1)*unit);
  }
}
const inputs=[];
for(const key of ['count','eligible','issue','pipe'])
  for(const [i,[,g]] of series[key].entries())inputs.push([['block',key,i],g,8]);
for(const [i,r] of cases.entries())if(r.kind==='fp4' && r.phase==='observed')
  inputs.push([['warp',i,r.requested],warp(i),1]);
assert.equal(inputs.length,17);assert.equal(ref.rows.length,17);
let total=0;
for(const [i,[name,g,mul]] of inputs.entries()){
  const q=ref.rows[i];assert.deepEqual(q.case,name);
  assert(q.unit===mul*2048*32768 && q.segments===g.length*128 && g.length*mul===1360);
  assert.deepEqual(q.results.map(r=>r.pad_ns),ref.pads);
  for(const r of q.results){certify(g,q.unit,r);total++}
}
console.log('R58 suffix certificates',total,'direct fallback checks',lastResort);

// Independently fill the same two mathematical examples backwards, latest
// release first. This does not simulate hardware or create measured samples.
const [pm,groups]=series.count[1],dt=[0],cnt=pm.map(x=>x[3]);
for(const row of pm)dt.push(dt.at(-1)+row[0]);
const aim=Math.ceil(3352000e6/32768);
const sum=a=>a.reduce((s,x)=>s+x,0);
const winners=[];
for(let j=0;j<pm.length;j++){
  let count=0;
  for(let i=j;i>=0;i--){
    count+=cnt[i];
    if(dt[j]-dt[i+1]<1e6 && dt[j+1]-dt[i]>=1e6 && count>=aim)winners.push([i,j,count]);
  }
}
assert.deepEqual(winners,[[3,66,102311037]]);
assert.equal(dt[66]-1e6,56663);
const k=pm.findIndex(x=>x[2]/x[1]>=.99);
const shift=Math.round(dt[k]-sum(pm.slice(Math.max(0,k-2),k).map(x=>x[0]*x[2]/x[1])));
assert.equal(shift,40524);
function reverse(over){
  const segments=[];
  for(const row of groups){
    let s=shift+32*row[0];
    for(const d of row.slice(1)){
      segments.push({s,t:s+32*d,remaining:16384});
      s+=32*d;
    }
  }
  segments.sort((x,y)=>x.t-y.t);
  const bins=[];
  for(let i=0;i<cnt.length;i++){
    const l=dt[i],r=dt[i+1];
    if(i===3){
      const x=over?59385:56663, n=over?0:16116;
      bins.push([l,x,n],[x,r,cnt[i]-n]);
    }else if(over && i===66)bins.push([l,1059385,cnt[i]],[1059385,r,0]);
    else bins.push([l,r,cnt[i]]);
  }
  let placed=0;
  const ready=[];
  for(const [a,b,n] of bins.reverse()){
    let need=n;
    while(segments.length && segments.at(-1).t>a)ready.push(segments.pop());
    ready.sort((x,y)=>x.s-y.s);
    while(need){
      const task=ready.at(-1);assert(task && Math.max(a,task.s)<Math.min(b,task.t));
      const v=Math.min(task.remaining,need);task.remaining-=v;need-=v;placed+=v;
      if(!task.remaining)ready.pop();
    }
    if(ready.length)assert(ready.at(-1).s<a);
  }
  assert.equal(placed,356515840);
  assert(!ready.length && !segments.length);
  if(over)assert.equal(sum(bins.filter(([a,b])=>59385<=a&&b<=1059385).map(x=>x[2])),102311037);
  else assert.equal(102311037-16116,aim-1);
}
reverse(true);reverse(false);
console.log('R58 both reverse allocations checked.');
