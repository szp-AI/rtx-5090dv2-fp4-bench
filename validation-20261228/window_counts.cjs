'use strict';
// Count endpoints second by second using a difference between cumulative
// totals. No active interval or receipt is removed if the machine is idle.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
function freq(times,start,stop,w){
  assert(Number.isSafeInteger(w)&&w>0&&stop-start>=w);
  const a=new Uint32Array(stop-start+1),bins=new Map();
  for(const t of times)if(start<t&&t<=stop)a[t-start]++;
  let lo=Infinity,hi=-Infinity;
  for(let j=1;j<a.length;j++){
    a[j]+=a[j-1];if(j<w)continue;
    const q=a[j]-a[j-w];bins.set(q,1+(bins.get(q)||0));lo=Math.min(lo,q);hi=Math.max(hi,q)
  }
  return [lo,Array.from({length:hi-lo+1},(_,j)=>bins.get(lo+j)||0)]
}
function build(parts,days){
  const left=parts[0].reports[0][0],right=parts.at(-1).reports.at(-1)[0];
  const data={confirmed:[],accepted:[],all_replies:[]};
  for(const part of parts){
    let remaining=part.reports.at(-1)?.[2]??0;
    for(const [t,k] of part.outcomes){
      if(k==='ok'){
        if(remaining>0){data.confirmed.push(t);remaining--}
        data.accepted.push(t)
      }else if(k!=='invalid'&&k!=='stale')continue;
      data.all_replies.push(t)
    }
    assert.equal(remaining,0)
  }
  const groups=Object.fromEntries(Object.entries(data).map(([k,v])=>[k,freq(v,left,right,86400)]));
  return {schema:'all-completed-windows/1',day_digest:require('node:crypto').createHash('sha256').update(days).digest('hex'),
    seconds:right-left,unit:2**53,groups}
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [t,l,r,w,v] of cases)assert.deepEqual(freq(t,l,r,w),v);
    console.log('Whole window cases',cases.length)
  }else{
    const src=JSON.parse(zlib.gunzipSync(fs.readFileSync(process.argv[2])));
    const x=build(src.parts,fs.readFileSync(path.join(__dirname,'production_days.json')));
    if(process.argv[3]!=='--preview')assert.deepEqual(x,JSON.parse(fs.readFileSync(path.join(__dirname,'window_counts.json'))));
    for(const [k,[lo,b]] of Object.entries(x.groups))console.log(k,b.reduce((a,b)=>a+b),lo,lo+b.length-1,b.at(-1))
  }
}
module.exports={freq,build};

