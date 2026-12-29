'use strict';
// Certify proposed rational bounds backwards. A bound is sharp only if the
// exact value also occurs. The verifier never searches for an optimal ratio.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),
  z=require('node:zlib'),H=require('node:crypto');
const sha=b=>H.createHash('sha256').update(b).digest('hex');
const get=f=>fs.readFileSync(path.join(__dirname,f));
const load=name=>JSON.parse(get(name+'.json'));
const ns=x=>Number.isSafeInteger(x)&&x>0;
function check(times,T,w,pair) {
  assert(ns(T)&&ns(w)&&T>=w);
  const [low,high]=pair;
  const x=[0],y=[T],count=[0];
  let last=0;
  for(let j=0;j<times.length;j++){
    const t=times[j];
    assert(ns(t)&&t>=last&&t<=T);
    if(t!==last){x.push(t);y.splice(y.length-1,0,t-1);count.push(j+1)}
    else count[count.length-1]++;
    last=t;
  }
  for(const [idx,[p,q]] of [low,high].entries()) {
    assert(Number.isSafeInteger(p)&&p>=0&&p<=times.length&&ns(q)&&q>=w&&q<=T);
    // For maximum, latest start per count, earliest end. For minimum,
    // earliest start per count, latest end. Suffix extremum over endpoints.
    const a=idx?y:x,b=idx?x:y;
    const s=idx?1n:-1n, v=BigInt(p),d=BigInt(q);
    const scaled=(i,t)=>s*(BigInt(count[i])*d-BigInt(t)*v);
    let j=count.length-1,best=null,achieved=false;
    for(let i=count.length-1;i>=0;i--){
      while(j>=0&&b[j]>=a[i]+w){
        const end=scaled(j,b[j]);
        if(best===null||end>best)best=end;
        --j;
      }
      if(best!==null){
        const start=scaled(i,a[i]);
        assert(best<=start,'violating long interval');
        if(best===start)achieved=true;
      }
    }
    if(idx){
      // Also scan the windows shrunk to exactly w. Include end w itself
      // even when no completion occurred at that instant.
      let left=0,top=0;
      for(let end=0;end<times.length;end++){
        while(times[left]<=times[end]-w)left++;
        top=Math.max(top,end+1-left);
      }
      const gain=BigInt(top)*d-v*BigInt(w);
      assert(gain<=0n,'violating fixed interval');
      if(gain===0n)achieved=true;
    }
    assert(achieved,'strict but not sharp');
  }
  return true;
}
function replay(a,b){
  const g=load('gap_comparison'),s=load('sustained_bands');
  assert.equal(sha(get('band_plan.json').toString('utf8').replace(/\r\n/g,'\n')),s.settings);
  assert.equal(sha(get('gap_comparison.json')),s.gap);
  for(const [key,filename]of [['immediate',a],['deferred',b]]){
    const zdata=z.gunzipSync(fs.readFileSync(filename)),q=JSON.parse(zdata);
    assert.equal(sha(zdata),g[key].source);
    const times=key==='immediate'?q.map(x=>x[6]):q.segment.rows.map(x=>x[7]-q.segment.start_ns);
    assert.equal(times.length,g[key].shots);
    for(const w of [1,10,60,300,900,1800])check(times,g[key].elapsed_ns,w*1e9,s[key][w*1e9]);
  }
  console.log('Verified two traces at six minimum durations, both extrema attained');
}
if(require.main===module) {
  if(process.argv[2]==='--fixtures'){
    const input=JSON.parse(fs.readFileSync(0));
    let calls=0;
    for(const [t,n,results]of input)
      for(const [k,r]of Object.entries(results)){check(t,n,Number(k),r);calls++}
    for(const pair of [[[0,3],[1,3]],[[1,3],[3,3]],[[1,3],[1,3]],[[0,3],[2,3]]])
      assert.throws(()=>check([1,2,5],5,3,pair));
    console.log('Exact interval certificates',calls);
  } else replay(process.argv[2],process.argv[3]);
}
module.exports={check,replay};
