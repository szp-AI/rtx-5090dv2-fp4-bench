'use strict';
// A minimum or maximum can move in the adverse direction only at a
// particular endpoint event. Test those events directly, with monotone
// search cursors, without constructing the Python union of cut points.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const assert=require('node:assert/strict');
const checkMeter=require('./policy_meter.cjs').check;
const {tighten}=require('./clock_consistency.cjs');
const ok=x=>Number.isSafeInteger(x)&&x>=0;
function sweep(data,first,last,width){
  assert(ok(first)&&ok(last)&&ok(width)&&width>0&&last-first>=width);
  const final=last-width;
  let prev=-1,energy=0,pos=[];
  for(const [a,b,c,x,y,w] of data){
    assert([a,b,c,x,y].every(ok)&&typeof w==='boolean');
    assert(prev<x&&x<=a&&a<=b&&b<=y&&energy<=c);
    if(w)pos.push([x,y]);
    prev=y;energy=c;
  }
  assert(data[0][1]<=first&&data.at(-1)[0]>=last);
  const a=data.findIndex(v=>v[0]>=first),b=data.findLastIndex(v=>v[1]<=first);
  const c=data.findLastIndex(v=>v[1]<=first+width),d=data.findIndex(v=>v[0]>=first+width);
  let lower=Math.max(0,data[c][2]-data[a][2]),upper=data[d][2]-data[b][2];
  let end=c;
  for(let i=a;i<data.length&&data[i][0]+1<=final;i++){
    const t=data[i][0]+1;
    while(end+1<data.length&&data[end+1][1]<=t+width)end++;
    lower=Math.min(lower,Math.max(0,data[end][2]-data[i+1][2]));
  }
  let begin=b;
  for(let i=d;i<data.length&&data[i][0]+1<=last;i++){
    const t=data[i][0]+1-width;
    while(begin+1<data.length&&data[begin+1][1]<=t)begin++;
    upper=Math.max(upper,data[i+1][2]-data[begin][2]);
  }
  let min=pos.filter(([x,y])=>first<=x&&y<=first+width).length,j=0;
  for(let i=0;i<pos.length;i++){
    const t=pos[i][0]+1;
    if(t<=first||t>final)continue;
    while(j<pos.length&&pos[j][1]<=t+width)j++;
    min=Math.min(min,Math.max(0,j-i-1))
  }
  return {width_ns:width,lower_mJ:lower,upper_mJ:upper,least_positive_readings:min};
}
function capture(bytes){
  const d=JSON.parse(bytes);
  assert(d.complete&&d.attempted_gpu&&['duration','pilot'].includes(d.mode));
  const start=d.origin_ns,stop=start+d.elapsed_ns;
  let inside=0,flags=0,below=0,lo=Infinity,hi=-Infinity;
  const v=[];
  for(const x of d.samples){
    v.push([x.e0_ns,x.e1_ns,x.delta_mJ,x.start_ns,x.sample_ns,x.W>0]);
    if(x.start_ns<start||x.sample_ns>stop)continue;
    assert(x.limit===400&&x.enforced===400&&x.W>=0&&x.W<2000);
    const val=Math.round(x.W*1000);
    assert(Math.abs(val-x.W*1000)<1e-4);
    lo=Math.min(lo,val);hi=Math.max(hi,val);inside++;
    if(x.flags&4){flags++;if(val<400000)below++}
  }
  const windows=[1,10,60,300,1800].filter(k=>k*1e9<=stop-start).map(k=>sweep(v,start,stop,k*1e9));
  return {schema:'sliding-energy/1',source:require('node:crypto').createHash('sha256').update(bytes).digest('hex'),
     elapsed_ns:stop-start,policy:tighten(d,checkMeter(d)),endpoints:sweep(v,start,stop,stop-start),
     inside,sampled_sw_limit:flags,flagged_below_400:below,watt_mW:[lo,hi],windows}
}
if(require.main===module){
  const input=process.argv[2];
  if(input==='--fixtures'){
    const trials=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [q,b] of trials){
      if(b===null)assert.throws(()=>sweep(...q));else assert.deepEqual(sweep(...q),b)
    }
    console.log('Window cases',trials.length)
  }else{
    let raw=zlib.gunzipSync(fs.readFileSync(path.join(input,'run.json.gz'))),out=capture(raw);
    const pilot=process.argv[3]==='--pilot';
    if(!pilot)assert.deepEqual(out,JSON.parse(fs.readFileSync(path.join(__dirname,'energy_sweep.json'))));
    console.log(JSON.stringify(out))
  }
}
module.exports={sweep,capture};

