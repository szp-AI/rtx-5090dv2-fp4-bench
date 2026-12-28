'use strict';
// Independent offline reconstruction. Uses a UTC count grid and explicit neighborhoods.
const assert=require('node:assert/strict'),fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path');
const B=1000000000n,abs=x=>x<0n?-x:x;
function data(file){
  const b=fs.readFileSync(file);
  return (file.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8');
}
function getMeter(power,meta,epoch){
  const origin=BigInt(data(meta).match(/"utc_origin_ns"\s*:\s*([0-9]+)/)[1]);
  const rows=data(power).trimEnd().split(/\r?\n/);
  const names=rows.shift().split(',');
  assert.equal(names[15],'wall_delta_ns');assert.equal(names[4],'delta_mJ');
  return rows.map(line=>{
    let q=line.split(',').map(BigInt);
    assert.equal(q.length,16);
    return [Number((origin+q[15])/B)-epoch,q]
  })
}
const delays=[0];
for(let i=1;i<=12;i++)delays.push(-30*i,30*i);
const filters=[['low_util',11,75],['low_instant',8,300000],['low_average',7,370000]];
const compare=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return a[i]-b[i];return 0};
function windowOf(doc,api,meters,l,h){
  let width=h-l,close=0,unobserved=0,trim=0,unions=[],jobs=new Set(),outcomes=new Map(),hits=[];
  for(const file of doc.parts){
    if(file.last<=l||file.first>h)continue;
    for(let t of file.jobs)jobs.add(t);
    for(let [t,typ] of file.outcomes){
      outcomes.set(t,(outcomes.get(t)||0)+1);
      if(typ==='ok'&&l<t&&t<=h)hits.push(t);
      if(typ!=='closed'||t>h)continue;
      let target=file.jobs.find(k=>k>t),end=target??file.last;
      if(end<=l)continue;
      if(t>l)close++;
      if(target===undefined||end>h)unobserved++;
      if(t<l||end>h)trim++;
      let lo=Math.max(l,t),hi=Math.min(h,end),v=unions.at(-1);
      if(v&&lo<=v[1])v[1]=Math.max(hi,v[1]);else unions.push([lo,hi]);
    }
  }
  const failures=api.filter(t=>l<t&&t<=h);
  const closure={closed:close,combined:unions.map(([a,b])=>b-a).sort((a,b)=>a-b),clipped:trim,unobserved_return:unobserved,
    failed_status:failures.length,failed_at_closure:failures.filter(t=>unions.some(([a,b])=>a<=t&&t<=b)).length};
  function measure(rows,ix){
    const grid=Array.from({length:width},()=>[]),step=ix===0?B:999713000n;
    let n=0,covered=0;
    for(const [t,z] of rows)if(t>l&&t<=h){
      let row=grid[t-l-1];if(!row.length)covered++;row.push(z);n++;
    }
    const sweeps=delays.map(offset=>{
      let mask=new Uint8Array(width);
      for(let t of hits){
        let u=(t-l-1+offset+width)%width;
        for(let j=Math.max(0,u-1);j<=u+1&&j<width;j++)mask[j]=1;
      }
      return mask;
    });
    const nearby=sweeps.map(mask=>mask.reduce((v,k,i)=>v+k*grid[i].length,0));
    const state={};
    for(const [name,col,threshold] of filters){
      let points=[];
      grid.forEach((values,i)=>{for(let line of values)if(line[col]<threshold)points.push(i)});
      state[name]={low:points.length,near:sweeps.map(mask=>points.reduce((sum,i)=>sum+mask[i],0))};
    }
    const rejected={boundary:0,event:0,job:0,clock:0,limit:0},windows=[];
    for(let t of hits){
      if(t-l<=15||h-t<15){rejected.boundary++;continue}
      let count=0,change=false;
      for(let j=t-15;j<=t+15;j++){count+=outcomes.get(j)||0;change||=jobs.has(j)}
      if(count!==1){rejected.event++;continue}
      if(change){rejected.job++;continue}
      let arr=grid.slice(t-l-16,t-l+15);
      assert.equal(arr.length,31);
      if(arr.some(v=>v.length!==1)){rejected.clock++;continue}
      let z=arr.flat();
      if(z.some((x,i)=>{
        if(!i)return false;
        let prev=z[i-1],delta=x[3]-prev[3];
        return x[0]!==prev[0]+1n||x[1]<=prev[3]||abs(delta-step)>50000000n||abs(x[15]-prev[15]-delta)>50000000n
      })){rejected.clock++;continue}
      if(z.some(v=>v[5]!==400000n||v[6]!==400000n)){rejected.limit++;continue}
      let q=[];
      for(let t of [4,14,24]){
        let a=z[t],b=z[t+4],min=Math.min(...z.slice(t,t+3).map(u=>Number(u[11])));
        q.push(Number(b[2]-a[2]+b[1]-a[1]),Number(b[4]-a[4]),min);
      }
      windows.push(q)
    }
    return {accepted:hits.length,rejected,windows:windows.sort(compare),
      raw:{samples:n,seconds:covered,repeated:n-covered,nearby,filters:state}}
  }
  return {seconds:width,receipts:hits.length,closure,meters:meters.map(measure)}
}
function replay(doc,failed,meters,anchor,record){
  let keys={discovery:windowOf(doc,failed,meters,anchor,anchor+43200)};
  if(meters.length===2)for(let [key,delay] of [['second',43200],['after_15min',44100]])
      keys[key]=windowOf(doc,failed,meters,anchor+delay,anchor+86400);
  assert.deepEqual(record,{schema:'local-receipt-energy-1',stage:meters.length===1?'first_half':'full',
      filters,offsets:delays,periods:keys});
  return Object.entries(keys).map(([k,v])=>({period:k,count:v.receipts,closures:v.closure.combined,
      meters:v.meters.map(y=>y.windows.length)}))
}
if(require.main===module){
    let [out,history,e,api,f,g,anchor,more]=process.argv.slice(2),epoch=Number(e);
    let failed=data(api).trimEnd().split(/\r?\n/).slice(1).map(s=>s.split(','))
        .filter(v=>v[4]==='0').map(v=>Number(BigInt(v[3])/B)-epoch);
    const meters=[getMeter(f,g,epoch)];
    if(more)meters.push(getMeter(path.join(more,'power.csv'),path.join(more,'method.json'),epoch));
    const src=require('./prl_source.cjs'),input=src.src(history);
    const fixture=process.argv[10]==='--synthetic';
    src.checked(input,epoch,fixture);
    if(!fixture)assert.equal(Number(anchor),src.plan.fixed);
    const val=replay(input,failed,meters,Number(anchor),JSON.parse(data(out)));
    console.log('Receipt and board-energy replay',JSON.stringify(val))
}
module.exports={windowOf,replay};

