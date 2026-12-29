'use strict';
// Independent suffix maximum, binary search on counts, and closed interval sweep.
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const path=require('node:path'),gzip=require('node:zlib');
const unit=70093866270720n,need=3352000n;
function maximum(rows,total,width,pad){
  const start=[],stop=[];
  assert(total>=width&&width>0);
  for(const [a,b] of rows){
    const lo=Math.max(0,a-pad-width),hi=Math.min(total-width,b+pad);
    assert(lo<=hi);
    start.push(lo);stop.push(hi);
  }
  let high=0,i=0;
  for(const [j,x] of start.entries()){
    while(stop[i]<x)i++;
    high=Math.max(high,j-i+1)
  }
  return high;
}
function longest(rows,pad,work=unit,rate=need){
  const n=rows.length,X=new Array(n),Y=new Array(n);
  assert(n>0);
  for(let j=n-1;j>=0;j--){
    const [s,r]=rows[j];
    let x=work*BigInt(j+1)-rate*BigInt(s-pad);
    X[j]=j<n-1&&X[j+1]>x?X[j+1]:x;
    Y[j]=rate*BigInt(r+pad)-work*BigInt(j);
  }
  function margin(k,quick){
    let worst=null;
    for(let i=0;i+k<=n;i++){
      let score=X[i+k-1]+Y[i];
      if(quick&&score>=0n)return score;
      if(worst===null||score>worst)worst=score;
    }
    return worst;
  }
  let l=1,h=n+1;
  while(l+1<h){
    const mid=Math.floor((l+h)/2);
    if(margin(mid,true)>=0n)l=mid;else h=mid
  }
  const deficit=margin(l+1,false);
  assert(deficit===null||deficit<0n);
  return {max_possible_launches:l,excluded_from_ns:Number(BigInt(l)*work/rate+1n),
          min_deficit_ops_for_larger_counts:deficit===null?null:String(-deficit)};
}
function verify(r,base,q){
  assert.equal(base.mode,'duration');assert.equal(q.version,1);
  assert.equal(q.times,base.times);assert.equal(base.n,r.length);
  assert.deepEqual(q.seconds,[1,5,10,60,300,1800]);
  const v=r.map(t=>[t[1],t[4]]);
  for(const [i,[a,b]] of v.entries()){
    assert(Number.isSafeInteger(a)&&Number.isSafeInteger(b)&&0<=a&&a<=b&&b<=base.elapsed_ns);
    if(i)assert(v[i-1][0]<=a&&v[i-1][1]<=b)
  }
  const expected=[0,1000000,5000000,20000000].map(p=>({
     ...longest(v,p),tolerance_per_endpoint_ns:p,
     overlap_counts:q.seconds.map(t=>maximum(v,base.elapsed_ns,t*1e9,p))
  }));
  assert.deepEqual(expected,q.cases);
  return expected.map(c=>[c.tolerance_per_endpoint_ns,c.excluded_from_ns,c.overlap_counts[0]]);
}
if(require.main===module){
  if(process.argv[2]==='--cases'){
    const cases=JSON.parse(fs.readFileSync(0));
    for(const [v,p,w,rate,answer] of cases){
      assert.deepEqual(longest(v,p,BigInt(w),BigInt(rate)),answer)
    }
    console.log('Validated cases',cases.length);
  }else{
    const read=k=>JSON.parse(fs.readFileSync(path.join(__dirname,k)));
    const base=read('gpu_run.json'),q=read('work_envelope.json');
    const raw=gzip.gunzipSync(fs.readFileSync(path.join(process.argv[2],'times.json.gz')));
    assert.equal(base.times,crypto.createHash('sha256').update(raw).digest('hex'));
    console.log(verify(JSON.parse(raw),base,q));
  }
}
module.exports={longest,maximum,verify};

