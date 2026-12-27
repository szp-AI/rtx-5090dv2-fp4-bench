'use strict';
// Independent walk of the numeric evidence. CPU only, standard Node.js modules.
// Reads the complete anonymous arrays. Does not perform or time GPU work.
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
function read(name) {
  const raw = readFileSync(join(__dirname, name));
  return JSON.parse(name.endsWith('.gz') ? gunzipSync(raw) : raw);
}
function close(a,b) {
  assert.ok(Number.isFinite(a) && Math.abs(a-b)<1e-7);
}
const expected=read('analysis.json.gz');
const input=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const plan=read('matrices/index.json');
const table=new Map();
function getGrid(idx){
  const g=[];
  for (const name of idx.parts) {
    assert.match(name,/^(?:observed-\d\d-\d|controls-\d\d)\.json\.gz$/);
    if(!table.has(name))table.set(name,read('matrices/'+name));
    const part=table.get(name).filter(x=>x.run===idx.run);
    assert.equal(part.length,1);
    assert.equal(part[0].first,g.length);
    for (const line of part[0].data) {
      assert.equal(line.length,8);
      g.push(line.map(series=>{
        assert.equal(series.length,input[idx.run].phase==='observed'?129:2);
        let x=0;
        return series.map((d,k)=>{
          assert.ok(Number.isSafeInteger(d)&&d>=(k?1:0));
          x+=32*d;
          return x;
        });
      }));
    }
  }
  assert.equal(g.length,170);
  assert.equal(createHash('sha256').update(JSON.stringify(g)).digest('hex'),idx.sha256);
  assert.equal(Math.min(...g.flat().map(v=>v[0])),0);
  return g;
}
const blank=()=>({any:0,two_same_peer:0,central:0,margin:0,central_mark:0,central_any_segment:0,segments:0,max_margin_ns:0});
function plus(dst,z){
  for(const f in dst)
    dst[f]=f==='max_margin_ns'?Math.max(dst[f],z[f]):dst[f]+z[f];
}
// Scan segments directly. Independent of the binary searches in the main replay.
function evaluate(group,skip,left,right,m){
  const y=blank();
  const span=right-left;
  for(let j=0;j<8;++j)if(j!==skip){
    let n=0;
    const v=group[j];
    for(let t=0;t<v.length&&v[t]<=right;t++){
      const a=v[t],b=v[t+1];
      if(a<left)continue;
      if(4*(a-left)>=span && 4*(right-a)>=span)y.central_mark=1;
      if(t+1>=v.length || b>right)continue;
      const gap=Math.min(a-left,right-b);
      if(4*gap>=span)y.central_any_segment=1;
      if(2*(b-a)>3*m)continue;
      n++;
      y.any=1;
      if(n>=2)y.two_same_peer=1;
      if(4*gap>=span)y.central=1;
      if(gap>=m)y.margin=1;
      y.max_margin_ns=Math.max(y.max_margin_ns,gap);
    }
    y.segments+=n;
  }
  return y;
}
function checkPeers(g,r){
  let anchors=0,local_n=0,matched=0;
  const ungated=blank(),local=blank(),own=blank(),other=blank();
  const lengths=[];
  for(const v of g.flat())for(let t=1;t<v.length;t++)lengths.push(v[t]-v[t-1]);
  lengths.sort((a,b)=>a-b);
  const h=lengths.length>>1,m=(lengths[h]+lengths[h-1])/2;
  assert.equal(m,r.median_ns);
  assert.equal(Math.max(150000,3*m),r.cut_ns);
  for(let i=0;i<170;i++){
    const seq=g[i],ref=g[(i+1)%170];
    for(let j=0;j<8;j++){
      const v=seq[j];
      for(let t=1;t<v.length;t++){
        const a=v[t-1],b=v[t];
        if(b-a<r.cut_ns)continue;
        anchors++;
        const z=evaluate(seq,j,a,b,m);
        plus(ungated,z);
        const covers=q=>q[0]<=a && q.at(-1)>=b;
        if(!seq.every(covers))continue;
        local_n++;plus(local,z);
        if(!ref.every(covers))continue;
        matched++;plus(own,z);plus(other,evaluate(ref,j,a,b,m));
      }
    }
  }
  const docs={anchors,local_n,matched,ungated,local,own,other};
  for(const [key,z] of Object.entries(docs))assert.deepEqual(z,r[key]);
}
// Use a multiway merge of the eight timestamp sequences; no sweep of
// long-interval boundaries. Each [t,next) has a constant eight-bit mask.
function bins(s,cut,t,end) {
  const p=s.map(v=>v.findIndex(z=>z>t));
  const out=new Array(s.length+1).fill(0);
  while(t<end) {
    let next=end,n=0;
    for(let i=0;i<s.length;i++){
      const v=s[i],q=p[i];
      assert.ok(q>0 && q<v.length && v[q-1]<=t && v[q]>t);
      if(v[q]-v[q-1]>=cut)n++;
      if(v[q]<next)next=v[q];
    }
    out[n]+=next-t;
    for(let i=0;i<s.length;i++)if(s[i][p[i]]===next)p[i]++;
    t=next;
  }
  return out;
}
function bounds(g) {
  return [Math.max(...g.map(v=>v[0])),Math.min(...g.map(v=>v.at(-1)))];
}
function checkTimes(g,r){
  const [a,b]=bounds(g.flat());
  assert.equal(r.span_ns,b-a);
  for(const [name,map] of [['group_ns',(i,j)=>g[i][j]],['regrouped_ns',(i,j)=>g[(i+j)%170][j]]]){
    const y=new Array(9).fill(0);
    for(let i=0;i<170;i++){
      const v=g[i].map((_,j)=>map(i,j));
      const h=bins(v,r.cut_ns,a,b);
      h.forEach((q,t)=>y[t]+=q);
    }
    assert.deepEqual(y,r[name]);
    assert.equal(y.reduce((sum,t,j)=>sum+t*j,0),r.long_warp_ns);
  }
}
function testErase(g,ops,r){
  const vars=[];
  let common=0,long=0;
  for(const s of g){
    const all=bins(s,r.cut_ns,...bounds(s))[8];
    common+=all;
    for(const v of s){
      let small=0;
      for(let i=1;i<v.length;++i){
        const d=v[i]-v[i-1];
        if(d<r.cut_ns)small+=d;else long+=d;
      }
      vars.push([small,all]);
    }
  }
  assert.equal(common,r.joint_group_ns);
  assert.equal(long,r.long_warp_ns);
  const rate=ppm=>vars.reduce((u,[a,b])=>u+1/(a+b*(1-ppm/1e6)),0)*ops/(1360*1000);
  close(rate(0),r.keep_common_tops);
  close(rate(1e6),r.erase_all_tops);
  assert.ok(Number.isInteger(r.min_uniform_ppm)&&r.min_uniform_ppm>0&&r.min_uniform_ppm<=1e6);
  assert.ok(rate(r.min_uniform_ppm-1)<3352 && rate(r.min_uniform_ppm)>=3352);
}
function testPool(g,r,ref){
  const op=1360*128*64*32*(ref.kind==='int8'?8192:32768);
  assert.equal(op,r.ops);
  assert.equal(op,ref.ops);
  const avg=xs=>op/1000*xs.reduce((u,x)=>u+1/x,0)/xs.length;
  const dur=g.flat().map(v=>v.at(-1)-v[0]);
  const groups=g.map(s=>Math.max(...s.map(v=>v.at(-1)))-Math.min(...s.map(v=>v[0])));
  close(op/1000/ref.wall_ns,r.wall_tops);
  close(avg(dur),r.warp_tops);
  close(avg(groups),r.group_tops);
  close(op/1000/Math.min(...dur),r.clone_tops);
}
function counters(){
  const z=read('../r38/g1/wave01/waves.json.gz');
  let n=0;
  for(const phase of ['tensor','occupancy']){
    const ranges=z.ranges[phase];
    const rows=z.rows.filter(r=>r.phase===phase);
    assert.equal(ranges.raw.length,34);
    for(const [i,record] of ranges.raw.entries()){
      const item=expected.counters[phase][i],src=rows[i];
      assert.equal(src.tag,item.tag);
      assert.equal(src.side,item.side);
      assert.equal(src.event_ns,item.event_ns);
      assert.equal(src.wall_ns,item.wall_ns);
      assert.deepEqual(ranges.metrics.map(x=>item.metrics[x]),record.counters);
      if(phase==='tensor'){
        const [el,act,,count]=record.counters;
        const op=510*128*64*128*2*65536;
        assert.equal(item.omma+item.qmma,count);
        assert.equal(item.omma*32768+item.qmma*16384,op);
        close(op/1000/src.wall_ns,item.wall_tops);
        close(op/1000/src.event_ns,item.event_tops);
        close(item.event_tops/(act/el),item.fixed_active_ratio_tops);
        close(3352*1e6/170*(act/op),item.required_active_mhz);
      }
      n++;
    }
  }
  return n;
}
let points=0,observed=0,pools=0,models=0;
for(let k=0;k<64;++k){
  assert.equal(plan[k].run,k);
  const g=getGrid(plan[k]);
  points+=g.flat().reduce((s,v)=>s+v.length,0);
  const ref=input[k];
  if(ref.phase!=='small'){
    const cost=expected.costs[pools++];
    assert.equal(cost.run,k);
    testPool(g,cost,ref);
  }
  if(ref.phase==='observed'){
    const d=expected.records[observed++];
    assert.equal(d.run,k);
    checkPeers(g,d);checkTimes(g,d);
    for(const e of d.sensitivity){testErase(g,ref.ops,e);models++;}
  }
}
const stats={points,observed,pools,models,ranges:counters()};
assert.deepEqual(stats,{points:2937600,observed:16,pools:48,models:24,ranges:68});
console.log(JSON.stringify(stats));
