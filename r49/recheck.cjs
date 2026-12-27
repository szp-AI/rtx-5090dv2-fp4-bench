'use strict';
// Discrete 32 ns occupancy bitmap and direct per-warp scan, independent of interval depth.
const {readFileSync}=require('node:fs'),{gunzipSync}=require('node:zlib'),{join}=require('node:path');
const assert=require('node:assert/strict');
function read(name){
  const raw=readFileSync(join(__dirname,name));
  return JSON.parse(name.endsWith('.gz')?gunzipSync(raw):raw);
}
const prev=read('../r46/matrices/index.json');
const old=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const expected=read('gaps.json.gz');
function grid(i) {
  const parts=prev[i].parts;
  const g=[];
  for(const f of parts){
    assert.match(f,/^observed-\d\d-\d\.json\.gz$/);
    const [a]=read('../r46/matrices/'+f);
    assert.equal(a.run,i);assert.equal(a.first,g.length);
    for(const s of a.data){
      g.push(s.map(v=>{
        let t=0;
        return v.map(z=>t+=z*32);
      }));
    }
  }
  assert.equal(g.length,170);
  return g;
}
function points(g) {
  const li=g.flat(),lo=Math.max(...li.map(v=>v[0])),hi=Math.min(...li.map(v=>v.at(-1)));
  assert.equal(li.length,1360);
  const bit=new Uint8Array((hi-lo)/32+1);
  for(const v of li)for(const x of v)if(x>=lo&&x<=hi)bit[(x-lo)/32]=1;
  assert(bit[0]&&bit.at(-1));
  const pairs=[];
  let stop=lo;
  for(let k=1;k<bit.length;k++)if(bit[k]){
    const t=lo+32*k;
    pairs.push([stop,t]);stop=t;
  }
  return pairs;
}
function middle(list){
  const q=list.sort((a,b)=>a-b);
  const n=q.length;
  return (q[n>>1]+q[(n-1)>>1])/2;
}
function median(g){
  const arr=[];
  for(const v of g.flat())for(let t=1;t<v.length;t++)arr.push(v[t]-v[t-1]);
  return middle(arr);
}
function recount(g,med,omit=[]){
  let anchors=0,any=0,two=0,central=0,margin=0;
  const pairs=[];
  for(let i=0;i<170;i++)for(let j=0;j<8;j++){
    const v=g[i][j];
    for(let t=0;t<128;t++){
      const a=v[t],b=v[t+1];
      if(b-a<150000||omit.some(([x,y])=>a<=x&&y<=b))continue;
      anchors++;
      let hit=false,repeat=false,mid=false,marg=false;
      for(let s=0;s<8;s++)if(s!==j){
        let count=0;
        const u=g[i][s];
        for(let k=0;k<128;k++){
          const c=u[k],d=u[k+1];
          if(c>=b)break;
          if(c<a||d>b||2*(d-c)>3*med)continue;
          hit=true;
          count++;
          if(count>1)repeat=true;
          if(c>=a+med && d<=b-med)marg=true;
          if(c>=(3*a+b)/4 && d<=(a+3*b)/4){
            mid=true;
            pairs.push([i,j,t,s,k]);
          }
        }
      }
      any+=hit;two+=repeat;central+=mid;margin+=marg;
    }
  }
  return {anchors,any,two,central,margin,pairs};
}
function same(measured,answer){
  for(const k of ['anchors','any','two','central','margin'])assert.equal(measured[k],answer[k]);
}
let gaps=0,witnesses=0;
for(const r of expected.records){
  const i=r.run,orig=grid(i),marks=points(orig),flat=orig.flat();
  const med=median(orig);
  assert.equal(med,r.median_ns);
  assert.equal(marks[0][0],r.first_ns);
  assert.equal(marks.at(-1)[1],r.last_ns);
  const long=r.gaps.map(d=>[d.left_ns,d.right_ns]);
  for(const q of [50000,100000,150000,200000])
    assert.deepEqual(marks.filter(([x,y])=>y-x>=q),long);
  const duration=long.reduce((sum,[x,y])=>sum+y-x,0);
  assert.equal(duration,r.total_ns);
  assert.equal(r.wall_ns,old[i].wall_ns);
  assert.equal(r.ops,old[i].ops);
  assert.equal(r.without_tops,r.ops/((r.wall_ns-duration)*1000));
  for(const gap of r.gaps){
    const delays=flat.map(v=>v.find(x=>x>gap.left_ns)-gap.right_ns);
    assert.equal(Math.min(...delays),0);assert.equal(Math.max(...delays),gap.max_ns);
    assert.equal(middle(delays),gap.median_ns);
    assert.equal(delays.filter(x=>x<=med).length,gap.within_median);
    assert.equal(delays[Math.ceil(1360*.95)-1],gap.p95_ns);
    assert.equal(delays[Math.ceil(1360*.99)-1],gap.p99_ns);
    gaps++;
  }
  const before=recount(orig,med);
  same(before,r.before);
  same(recount(orig,med,long),r.untouched);
  assert.deepEqual(before.pairs,r.witnesses.map(w=>[w.group,w.anchor,w.step,w.peer,w.slot]));
  for(const w of r.witnesses){
    const v=orig[w.group][w.anchor],u=orig[w.group][w.peer];
    const passed=long.filter(([a,b])=>v[w.step]<=a&&b<=v[w.step+1]);
    assert.equal(passed.length,1);
    const [l,b]=passed[0];
    assert.equal(w.gap_left_ns,l);
    assert.equal(u[w.slot]-b,w.peer_after_ns);
    assert.equal(v[w.step+1]-b,w.anchor_after_ns);
    assert(u[w.slot-1]<=l&&u[w.slot]>=b);
    witnesses++;
  }
  const short=orig.map(s=>s.map(v=>v.map(x=>{
     let offset=0;
     for(const [a,b] of long)if(x>a)offset+=b-a;
     return x-offset;
  })));
  assert.equal(median(short),r.shifted_median_ns);
  same(recount(short,med),r.fixed);
  same(recount(short,r.shifted_median_ns),r.updated);
  const pooled=short.flat().reduce((s,v)=>s+1/(v.at(-1)-v[0]),0)*r.ops/1360/1000;
  assert(Math.abs(pooled-r.pooled_without_tops)<1e-7);
}
assert.equal(expected.records.length,16);
assert.equal(gaps,15);assert.equal(witnesses,23);
console.log(JSON.stringify({gaps,witnesses,records:expected.records.length}));
