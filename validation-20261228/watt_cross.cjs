'use strict';
// Evaluate every 1 s-aligned start from prefix sums. Compare all corners,
// reducing fractions with integer arithmetic only after a maximum is known.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const B=1e9;
function rate(q,t){
  let upper=[],lower=[],right=0,left=0,offset=0,min=Infinity,max=0;
  const prefix=[[0,0,0]];
  for(let s=0;s<=t;s++){
    const p=s*B;
    while(left+1<q.length&&q[left+1].e1_ns<=p)left++;
    while(right<q.length&&q[right].e0_ns<p)right++;
    assert(q[left].e1_ns<=p&&p<=q[right].e0_ns&&left<=right);
    upper.push(q[right].delta_mJ);lower.push(q[left].delta_mJ);
    if(s===t)break;
    let cost=Infinity,mean,l=Infinity,h=0,count=0;
    for(let k=left;k<q.length&&q[k].e1_ns<p+B;k++){
      const v=q[k],a=v.e1_ns,c=v.sample_ns;
      if(a<p||c>p+B)continue;
      assert(c>a);
      const d=Math.abs((c-p)+(a-p)-B),m=Math.round(v.W*1000);
      if(d<cost){cost=d;mean=m}
      l=Math.min(l,m);h=Math.max(h,m);count++;
    }
    assert(count);min=Math.min(min,count);max=Math.max(max,count);offset=Math.max(offset,cost);
    prefix.push([l,mean,h].map((x,j)=>prefix[s][j]+x))
  }
  return {prefix,lower,upper,readings:[min,max],maximum_offset_x2_ns:offset}
}
function reduced(a,b){
  let x=a,y=b;
  while(y)[x,y]=[y,x%y];
  return [a/x,b/x]
}
function scan(prefix,lower,upper,n){
  const windows=prefix.length-n;
  let pos=0,counts=[0,0],worst=[null,null];
  for(let b=n;b<prefix.length;b++){
    const a=b-n,lo=lower[b]-upper[a],hi=upper[b]-lower[a];
    if(lo<=0)continue;
    pos++;
    for(let k=0;k<2;k++){
      let pass=true;
      for(let i=1-k;i<=1+k;i++)for(const e of [lo,hi]){
        const w=Math.abs(prefix[b][i]-prefix[a][i]-e);
        if(w*20>e)pass=false;
        const pair=worst[k];
        if(!pair||BigInt(w)*BigInt(pair[1])>BigInt(pair[0])*BigInt(e))worst[k]=[w,e]
      }
      counts[k]+=Number(pass);
    }
  }
  return {seconds:n,windows,positive_ranges:pos,within_5pct:counts,worst_fraction:worst.map(q=>q&&reduced(...q))}
}
function verify(raw,report){
  const d=JSON.parse(raw);
  assert(d.complete&&d.mode==='duration'&&d.elapsed_ns>=1800*B);
  const v=d.samples.map(x=>({e0_ns:x.e0_ns-d.origin_ns,e1_ns:x.e1_ns-d.origin_ns,sample_ns:x.sample_ns-d.origin_ns,W:x.W,delta_mJ:x.delta_mJ}));
  const {prefix,lower,upper,readings,maximum_offset_x2_ns}=rate(v,1800);
  const out={schema:'watt-cross/1',source:require('node:crypto').createHash('sha256').update(raw).digest('hex'),
    seconds:1800,readings,maximum_offset_x2_ns,integral_mJ:prefix.at(-1),
    counter_mJ:[lower.at(-1)-upper[0],upper.at(-1)-lower[0]],
    ranges:[20,60,300,1800].map(k=>scan(prefix,lower,upper,k))};
  assert.deepEqual(out,report);
  return out
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const seq=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [rows,ends,n,result] of seq){
      const v=[[0,0,0]];
      for(const row of rows)v.push(v.at(-1).map((x,k)=>x+row[k]));
      assert.deepEqual(scan(v,ends.map(r=>r[0]),ends.map(r=>r[1]),n),result)
    }
    console.log('1 Hz integrals',seq.length)
  }else{
    console.log(JSON.stringify(verify(zlib.gunzipSync(fs.readFileSync(path.join(process.argv[2],'run.json.gz'))),
      JSON.parse(fs.readFileSync(path.join(__dirname,'watt_cross.json'))))));
  }
}
module.exports={scan,rate,verify};

