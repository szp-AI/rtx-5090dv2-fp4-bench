'use strict';
// Independent exact cover using one variable per slot. Does not enumerate the
// hits in chronological order or invoke the Python search.
const fs=require('node:fs'),P=require('node:path'),hash=require('node:crypto'),a=require('node:assert/strict');
const get=k=>fs.readFileSync(P.join(__dirname,k)),sha=b=>hash.createHash('sha256').update(b).digest('hex');
const spec=JSON.parse(get('tap_phase.json'));
a.equal(sha(get('tap_phase.py')),spec.source);
a.equal(spec.measured_device,false);a.equal(spec.credited_operations,0);
const range=n=>Array.from({length:n},(_,i)=>i),order=(x,y)=>x-y,mod=(x,n)=>((x%n)+n)%n;
function verifyRows(){
 const seen=new Set();
 for(const d of spec.rows){
  const {m,kind,period}=d;
  a([1,3,6].includes(m));a(!seen.has(m+'-'+kind));seen.add(m+'-'+kind);
  a.equal(period,kind==='original'||(kind==='block30'&&m===6)?60:kind==='block30'?900:360);
  const r=range(period).map(i=>{
    if(kind==='original')return i%30;
    if(kind==='block30')return (i%30+({1:7,3:1,6:0})[m]*Math.floor(i/30))%30;
    a.equal(m,({first180:1,tight31:1,three:3,six:6})[kind]);
    const j=i%12;
    return ((spec.policies[kind][j]+(i-j)/12)*(m===6?7:1))%30;
  });
  a.equal(sha(Buffer.from(r)),d.cycle_sha256);
  const strip=(j,g,job)=>mod(g-j-7*r[job%period],30);
  const cutoff=[64,180,256,360];
  for (const [grouped,output] of [[true,d.groups],[false,d.fixed_copy]]) {
    const q=grouped?30/m:30;
    for(const [name,factor] of [['all',1],['slot',6],['slot_mark',12]]){
      let count={64:0,180:0,256:0,360:0},blind=0,latest=0,min=Infinity,max=0;
      for(let row=0;row<factor;row++)for(let g=0;g<30;g++){
        // Translating the output group by the segment end relabels the
        // same coverage grid. Count each of the 30 distinct segment ends.
        let first=-1,prev=-1;
        for(let i=row;i<period;i+=factor)if(strip(0,g,i)%q===0){
          if(first<0)first=i;
          else {max=Math.max(max,i-prev);min=Math.min(min,i-prev)}
          prev=i;
        }
        for(const n of cutoff)if(first<0||first>=n)count[n]+=30;
        if(first<0)blind+=30;
        else {
          latest=Math.max(latest,first+1);min=Math.min(min,first+period-prev);max=Math.max(max,first+period-prev)
        }
      }
      a.deepEqual(output[name],{cases:factor*900,blind,miss_64:count[64],miss_180:count[180],
       miss_256:count[256],miss_360:count[360],shortest:min/factor,longest:blind?null:max/factor,max_first:blind?null:latest});
    }
  }
  const counts=range(period).map(i=>{
    const strips=new Set();
    for(let k=i;k<i+6;k++)for(let pass=0;pass<m;pass++)strips.add((7*r[k%period]+30*pass/m)%30);
    return strips.size;
  });
  a.equal(Math.min(...counts),d.min_strips_per_six);a.equal(Math.max(...counts),d.max_strips_per_six);
  a.equal(d.min_strips_per_six,Math.min(30,6*m));a.equal(d.bytes_per_job,30*(2*16384+557056*m));
  a.equal(d.calls_per_job,30*(2+m));a.equal(d.extra_operations,0);
 }
 a.equal(seen.size,10);
}
function search(q,disp,multiple,first,cap,checkProjection=false){
 const T=12*q,minimum=multiple===1?6:5,answers=[];
 const choices=range(6).map(s=>{
   const rows=[];
   for(let x=s;x<(s?T:1);x+=12)for(let z of first?[disp]:[-disp,disp]){
     const y=(x+T/2+z)%T;
     if(x%multiple===0&&y%multiple===0)rows.push([x,y]);
   }
   return rows;
 });
 function visit(k,sorted){
   const ds=sorted.map((x,j)=>(sorted[j+1]??T)-x);
   if(Math.min(...ds)<minimum||ds.reduce((n,v)=>n+Math.ceil(v/cap),0)>12)return;
   if(k===6){
     if(checkProjection){
       const short=sorted.map(x=>x%120).sort(order);
       const g=short.map((x,j)=>(short[j+1]??120)-x);
       if(Math.max(...g)>19||Math.min(...g)<6)return;
     }
     answers.push(sorted);return
   }
   for(let c of choices[k])visit(k+1,[...sorted,...c].sort(order));
 }
 for(const p of choices[0])visit(1,p);
 answers.sort((a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return a[i]-b[i];return 0});
 return answers
}
function proof(){
  const z=spec.proof.normalized;
  const param=[[30,6,1,false,31],[30,6,1,true,33],[10,6,1,false,19],[30,30,5,false,35]];
  const counts=[];
  for(let j=0;j<4;j++){
    const b=z[j],p=param[j],list=search(...p);
    a.deepEqual([b.q,b.pair_displacement,b.multiple,b.require_first,b.cap],p);
    a.equal(list.length,b.solutions);counts.push(list.length);
    a.equal(sha(JSON.stringify(list)),b.sorted_digest);
    a.equal(b.smaller,0);
    p[4]--;a.equal(search(...p).length,0);
  }
  a.deepEqual(counts,[12,3,1012,12]);
  a.equal(spec.proof.three_lifts,counts[2]*3**5);
  const tri=[37,38].map(bound=>search(30,6,1,false,bound,true).length);
  a.deepEqual(tri,[0,24]);a.deepEqual(tri,spec.proof.three_at_37_38);
  console.log("Slot-order search and sliding windows",counts,tri);
}
function checkSource(folder){
 const q=P.resolve(folder),locked=k=>fs.readFileSync(P.join(q,k));
 const reference=locked('r115/host115.json');a.equal(sha(reference),'86f01e89f4fc58c1bac6cb9cf3a1c3bd1df962848594b7499d5741fd2cf29dd0');
 const d=JSON.parse(reference);
 a.equal(d.hardware,false);a.equal(d.extra_ops,0);
 const sums=[0,0];
 for(const [j,m] of [0,1,3,6].entries()){
   const {prefix,segment}=d.rehearsal[j];a.equal(prefix.marks.length,64);a.equal(segment.units,64);
   for(const [i,mark] of prefix.marks.entries()){
     a.deepEqual(mark.slice(0,5),[i,i%30,i%12<6?150:105,60+30*m,983040+m*16711680]);
     sums[0]+=mark[3];sums[1]+=mark[4];
   }
 }
 a.deepEqual(sums,[d.transfers,d.checked_bytes]);
 console.log("Original four independent sixty-four job runs",sums);
}
verifyRows();proof();
if(process.argv[2])checkSource(process.argv[2]);
