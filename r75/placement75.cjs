'use strict';
// Independent partitions from the same anonymous relative observations.
const a=require('node:assert/strict'),z=require('node:zlib'),c=require('node:crypto'),fs=require('node:fs'),path=require('node:path');
const {replay,control}=require('./check75.cjs');
function series(v){
 if(!v.length)return [];
 const n=v.length;v.sort((x,y)=>x-y);
 return [n,v[0],v[(n-1)>>1]+v[n>>1],v[n-1],v.reduce((a,b)=>a+b,0)];
}
function panel(rows){
 const groups=[[],[]];
 for(let r of rows)if(r.p)groups[+(r.p.extra>0)].push(r);
 const [balanced,uneven]=groups.map(g=>({n:g.length,wall_ns:series(g.map(q=>q.wall_ns)),
  event_ns:series(g.map(q=>q.event_ns)),tail_ns:series(g.map(q=>q.p.tail_ns)),
  residual_ns:series(g.map(q=>q.wall_ns-q.p.tail_ns)),over:g.filter(q=>q.wall_ns>127e6).length,
  last_high:g.filter(q=>q.p.last_excess).length,last_max:g.filter(q=>q.p.last_maximum).length}));
 const separation_ns=(uneven.n&&balanced.n)?uneven.wall_ns[1]-balanced.wall_ns[3]:null;
 return {unknown:rows.length-balanced.n-uneven.n,balanced,uneven,separation_ns};
}
function audit(b){
 const raw=JSON.parse(z.gunzipSync(b)),rows=[],freq={};
 for(const s of raw.rows){
    if(s.phase!=='measure'||s.mode<2)continue;
    const p=s.tag==='d2'?control(s.markers):replay(s.warps,s.markers,s.mode===3,s.event_ns,s.wall_ns).placement;
    if(p){
       const k=JSON.stringify([s.tag,p.extra,p.above]);freq[k]=(freq[k]||0)+1;
    }
    rows.push({p,...s});
 }
 a.equal(rows.length,240);
 function group(k){
   const set=new Set(rows.map(r=>r[k]));
   return Object.fromEntries([...set].map(x=>[x,panel(rows.filter(r=>r[k]===x))]));
 }
 const sensitivity=Array.from({length:12},(_,j)=>{
   const m=122+j;let i=0,h=0;
   for(let r of rows)if(r.p){if(r.p.extra)h+=+(r.wall_ns<=m*1e6);else i+=+(r.wall_ns>m*1e6)}
   return [m,i,h];
 });
 const extra_counts=Object.keys(freq).map(q=>[JSON.parse(q),freq[q]]).sort(([x],[y])=>
    x[0]===y[0]?x[1]-y[1]||x[2]-y[2]:x[0]<y[0]?-1:1);
 return {source:c.createHash('sha256').update(b).digest('hex'),threshold_ns:127e6,all:panel(rows),
    tags:group('tag'),inputs:group('index'),rounds:group('side'),extra_counts,sensitivity,causal:false};
}
const x=audit(require('./archive75.cjs').run());
if(process.argv[2]==='--show')console.log(JSON.stringify([x.all,x.extra_counts,x.sensitivity]));
else{
  a.deepEqual(x,JSON.parse(fs.readFileSync(path.join(__dirname,'placement75.json'))));
  console.log('R75 verified placement across all positions',x.all.balanced.n,x.all.uneven.n);
}
