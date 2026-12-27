'use strict';
// Exhaustive comparison on public R46 anonymous grids. All times use 32 ns ticks.
const fs=require('node:fs'), z=require('node:zlib'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
function read(name){let d=fs.readFileSync(path.join(root,name));return JSON.parse(name.endsWith('.gz')?z.gunzipSync(d):d)}
const plan=read('r46/matrices/index.json'),src=read('r38/DV2-Frontier/partition01.json.gz').runs;
const n=170,c=8,cut=150000;
const zeros=()=>Array(n).fill(0),matrix=()=>Array.from({length:n},zeros);
function panel(){return {den:matrix(),hit:matrix()}}
function classify(first,last,minimum){
 let m=[0,0,0,0];
 for(let r=1;r<n;r++)for(let s=0;s<r;s++){
   if([first,last].some(p=>Math.min(p.den[s][r],p.den[r][s])<minimum))continue;
   let ix=0;
   for(let f of [first,last])ix=2*ix+Number(f.hit[r][s]+f.hit[s][r]>0);
   m[ix]++;
 }
 return m;
}
// Compare destinations on the exact same anchors. Select only on the
// first half and keep every outcome, including both types of tie.
function compare(first,last){
 let agree=0,flip=0,sites=0,none=0,both=0;
 for(let s=0;s<n;s++){
   if(Math.min(first.den[s][s],last.den[s][s])<4)continue;
   sites++;
   for(let j=1;j<n;j++)if(j!==s)for(let k=0;k<j;k++)if(k!==s){
     const a=Number(first.hit[s][j]>0)-Number(first.hit[s][k]>0);
     const b=Number(last.hit[s][j]>0)-Number(last.hit[s][k]>0);
     if(a*b>0)agree++;
     else if(a*b<0)flip++;
     else if(a&&last.hit[s][j])both++;
     else if(a)none++;
   }
 }
 return [sites,agree,flip,none,both];
}
function run(i){
 const g=[],delta=[],timestamps=new Set();
 let lo=0,hi=1e9;
 for(let fn of plan[i].parts){
   assert.match(fn,/^observed-\d\d-\d\.json\.gz$/);
   const [p]=read('r46/matrices/'+fn);
   assert.equal(i,p.run);assert.equal(g.length,p.first);
   for(let group of p.data){
     assert.equal(group.length,c);
     g.push(group.map(line=>{
       let t=0;
       assert.equal(line.length,129);
       const v=line.map((d,j)=>{t+=d;if(j)delta.push(d);timestamps.add(t);return t});
       lo=Math.max(lo,v[0]);hi=Math.min(hi,v[128]);return v;
     }));
   }
 }
 assert.equal(g.length,n);
 delta.sort((a,b)=>a-b);
 const med=(delta[delta.length/2-1]+delta[delta.length/2])/2;
 const first=g.map(q=>Math.max(...q.map(v=>v[0]))),last=g.map(q=>Math.min(...q.map(v=>v[128])));
 const marks=[...timestamps].filter(t=>lo<=t&&t<=hi).sort((a,b)=>a-b);
 const gaps=[];
 for(let j=1;j<marks.length;j++)if((marks[j]-marks[j-1])*32>=cut)gaps.push([marks[j-1],marks[j]]);
 const anchors=[];
 let raw=0,untouched=0;
 for(let s=0;s<n;s++)for(let skip=0;skip<c;skip++){
   const v=g[s][skip];
   for(let k=0;k<128;k++){
     const a=v[k],b=v[k+1];
     if((b-a)*32<cut)continue;
     raw++;
     if(gaps.some(([x,y])=>a<=x&&y<=b))continue;
     untouched++;
     if(first[s]>a||last[s]<b)continue;
     anchors.push({s,skip,a,b,L:3*a+b,R:a+3*b,common:lo<=a&&b<=hi});
   }
 }
 anchors.sort((a,b)=>a.L-b.L);
 const den=zeros(),hit=zeros(),both=zeros(),strict=zeros(),all=zeros();
 const pairs=panel(),early=panel(),late=panel();
 for(let t=0;t<n;t++){
   const idx=Array(c).fill(0);
   for(const a of anchors){
     if(first[t]>a.a||last[t]<a.b)continue;
     const off=(t-a.s+n)%n;
     const v=g[t];
     let doubled=0,normal=0;
     for(let j=0;j<c;j++){
       if(a.skip===j)continue;
       const w=v[j];
       let k=idx[j];
       while(k<129&&4*w[k]<a.L)k++;
       idx[j]=k;
       while(k<128&&4*w[k+1]<=a.R){
          doubled=1;
          if(2*(w[k+1]-w[k])<=3*med){normal=1;break}
          k++;
       }
       if(normal)break;
     }
     den[off]++;hit[off]+=normal;both[off]+=doubled;
     if(a.common){
       strict[off]+=normal;all[off]++;
       let bucket=2*a.b<=lo+hi?early:2*a.a>=lo+hi?late:null;
       if(bucket){bucket.den[a.s][t]++;bucket.hit[a.s][t]+=normal}
     }
     pairs.den[a.s][t]++;pairs.hit[a.s][t]+=normal;
   }
 }
 let nopair=0,nohit=0;
 for(let j=0;j<n;j++)for(let k=0;k<j;k++){
    const v=pairs.den[k][j]+pairs.den[j][k],h=pairs.hit[k][j]+pairs.hit[j][k];
    if(!v)nopair++;
    else if(!h)nohit++;
 }
 assert.equal(den[0],anchors.length);
 assert(all.every(x=>x===all[0]));
 return {run:i,kind:src[i].kind,blocks:src[i].requested,median_ns:med*32,gaps:gaps.length,raw,untouched,
   local:anchors.length,common:all[0],den,hit,both,strict,emptyPairs:nopair,noHit:nohit,
   early:anchors.filter(a=>a.common&&2*a.b<=lo+hi).length,
   late:anchors.filter(a=>a.common&&2*a.a>=lo+hi).length,
   split:[1,4,8].map(f=>classify(early,late,f)),comparison:compare(early,late)};
}
const rows=src.flatMap((r,i)=>r.phase==='observed'?[run(i)]:[]);
assert.equal(rows.length,16);
assert.deepEqual(rows,read('r50/offsets.json.gz').runs);
console.log(JSON.stringify({runs:rows.length,offsets:n-1,fields:['den','hit','both','strict'],per_direction_thresholds:[1,4,8]}));
