'use strict';
// Independent reconstruction: enumerate pairs and residue classes, then
// scan each target warp directly using four times each integer timestamp.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const hash=v=>require('node:crypto').createHash('sha256').update(JSON.stringify(v)).digest('hex');
function read(p){
 const raw=fs.readFileSync(path.join(__dirname,p));
 return JSON.parse(p.endsWith('.gz')?zlib.gunzipSync(raw):raw);
}
const all=read('summary.json.gz').runs,idx=read('../r46/matrices/index.json'),meta=read('../r38/DV2-Frontier/partition01.json.gz').runs;
const n=170,sort=a=>a.sort((x,y)=>x-y),sum=a=>a.reduce((x,y)=>x+y,0);
function grid(i){
 let g=Array(n),q=0;
 for(const name of idx[i].parts){
   assert.match(name,/^(?:observed-\d\d-\d|controls-\d\d)\.json\.gz$/);
   const [p]=read('../r46/matrices/'+name).filter(r=>r.run===i);
   assert.equal(p.first,q);
   for(let row of p.data){
     g[(53*q++)%n]=row.map(v=>{let s=0;return v.map(x=>s+=32*x)});
   }
 }
 assert.equal(q,n);
 return g;
}
function trend(v){
 const rows=Array.from({length:85},()=>[0,0,0,0]);
 function put(i,j){
    let entry=rows[(j-i+n)%n-1],d=v[j]-v[i];
    entry[i%2]+=Math.abs(d);
    if(d)entry[d>0?2:3]++;
 }
 for(let i=1;i<n;i++)for(let j=0;j<i;j++){
    if(i-j<=85)put(j,i);
    if(i-j>=85)put(i,j);
 }
 const a=rows.map(x=>x[0]+x[1]),value=a[0];
 sort(a);
 return {d:[rows[0],rows[1],rows[52]],rank:[a.indexOf(value)+1,a.lastIndexOf(value)+1],all85:hash(rows)};
}
function split(first,t){
 let records=[];
 for(let shift=0;shift<34;shift++){
   let tr=0,te=0;
   for(let q=0;q<n;q++){
     const a=(q+shift)%n,b=(a+1)%n,s=a%2?-1:1;
     const local=q%34;
     if(local<16)tr+=s*Math.abs(first[b]-first[a]);
     if(local>=17&&local<33)te+=s*Math.abs(t[b]-t[a]);
   }
   records.push([Math.abs(tr),Math.abs(te),Math.sign(tr*te)||0]);
 }
 return records.sort((a,b)=>a[0]-b[0]||a[1]-b[1]||a[2]-b[2]);
}
function center(g){
 const lines=g.flat(),low=Math.max(...lines.map(v=>v[0])),high=Math.min(...lines.map(v=>v[128]));
 let gaps=[],lengths=[];
 const stamps=new Set();
 for(let v of lines)for(let k=0;k<129;k++){
    if(k)lengths.push(v[k]-v[k-1]);
    if(v[k]>=low&&v[k]<=high)stamps.add(v[k]);
 }
 let old=low;
 for(let t of sort([...stamps])){
    if(t-old>=150000)gaps.push([old,t]);
    old=t;
 }
 sort(lengths);
 const z=lengths.length/2;
 const med2=lengths[z]+lengths[z-1];
 const side=()=>[[0,0],[0,0]],pairing=Array.from({length:2},()=>[side(),side(),side()]);
 let direction=[side(),side(),side()],count=[0,0,0];
 for(let s=0;s<n;s++)for(let j=0;j<8;j++){
   const v=g[s][j];
   for(let k=0;k<128;k++){
     const a=v[k],b=v[k+1];
     if(a<low||b>high||b-a<150000||gaps.some(([x,y])=>x>=a&&y<=b))continue;
     const buckets=[0];
     if(2*b<=low+high)buckets.push(1);
     else if(2*a>=low+high)buckets.push(2);
     for(let m of buckets)count[m]++;
     for(let [d,num] of [1,2,53].entries())for(let o=0;o<2;o++){
        let mask=0;
        const dest=(s+(o?-num:num)+n)%n;
        for(let l=0;l<8;l++){
          const t=g[dest][l];
          for(let p=1;p<=128&&4*t[p]<=a+3*b;p++){
             if(4*t[p-1]>=3*a+b&&4*(t[p]-t[p-1])<=3*med2){mask|=1<<l;break}
          }
        }
        const options=[+(!!(mask&~(1<<j))),+(!!mask)];
        for(let r=0;r<2;r++){
           direction[d][o][r]+=options[r];
           if(d!==1)for(let m of buckets)pairing[d/2][m][(o?dest:s)%2][r]+=options[r];
        }
     }
   }
 }
 return {count,direction,pairing};
}
function review(i){
 const g=grid(i),m=meta[i];
 const middle=fn=>g.map(h=>{const v=sort(h.map(fn));return v[3]+v[4]});
 const start=middle(v=>v[0]),duration=middle(v=>v.at(-1)-v[0]),end=middle(v=>v.at(-1));
 const a=trend(start);
 const r={run:i,kind:m.kind,blocks:m.requested,phase:m.phase,start:a,span:trend(duration),end:trend(end),cv:split(start,duration),
   chosen:[0,2].map(j=>a.d[j][0]===a.d[j][1]?null:Number(a.d[j][1]<a.d[j][0]))};
 if(m.phase!=='small'){
    r.model=[1,53].map(d=>[0,1].map(offset=>{
      let t=0n;
      for(let j=offset;j<n;j+=2){
         const q=g[j].concat(g[(j+d)%n]);
         const window=Math.max(...q.map(v=>v.at(-1)))-Math.min(...q.map(v=>v[0]));
         t+=BigInt(m.ops)*1000000n/BigInt(85*window);
      }
      return Number(t);
    }));
 }
 if(m.phase==='observed')r.markers=center(g);
 return r;
}
assert.equal(all.length,64);
for(let i=0;i<64;i++)assert.deepEqual(review(i),all[i]);
console.log('Matched all 64 runs, 85 cyclic distances, 34 splits per run, 16 marker grids and 48 model records.');
