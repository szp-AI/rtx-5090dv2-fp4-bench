'use strict';
// Recompute all intervals with cyclic gaps. Reconstruct all contiguous transfer offsets.
const path=require('node:path'),fs=require('node:fs'),A=require('node:assert/strict');
const hash=v=>require('node:crypto').createHash('sha256').update(JSON.stringify(v)).digest('hex');
const rows=(n,f)=>Array.from({length:n},(_,i)=>f(i));
const sum=x=>x.reduce((s,v)=>s+v,0);
const doc=JSON.parse(fs.readFileSync(path.join(__dirname,'cases128.json')));
const total=360,unit=17*8192*4,pad=16384,body=unit*30;
const toSet=x=>[...new Set(x)].sort((x,y)=>x-y);
function gaps(input,period=30){
 const a=toSet(input);
 return a.map((v,i)=>(a[i+1]??a[0]+period)-v);
}
function canonical(i){return (Math.floor(i/2)+15*(i%2))%30;}
function original(m,num){
 const q1=[0,25,20,3,28,23,15,10,5,18,13,8],q6=[0,3,6,9,12,15,13,16,19,22,25,28];
 const q3=num===119?[0,8,3,14,29,7,16,25,20,28,13,22]:[0,16,3,22,8,27,14,0,19,6,25,12];
 const p=[0,1,3,6,7,9,12,14,15,18,20,21,23,26,27,29,2,4,5,8,10,11,13,16,17,19,22,24,25,28];
 return rows(total,i=>{
   const j=num===112?i:(({1:q1,3:q3,6:q6})[m][i%12]+Math.floor(i/12))%30;
   return rows(m,k=>(num===123&&m===1?p[j]:7*j+k*30/m)%30);
 });
}
function measure(seq,stride){
 const hits=rows(stride*30,()=>[]);
 for (const [i,s] of seq.entries()) for (const n of s)hits[30*(i%stride)+n].push(Math.floor(i/stride));
 const blind=30*hits.filter(t=>!t.length).length;
 const wait=blind?null:Math.max(...hits.flatMap(a=>gaps(a,360/stride)));
 const first=blind?null:Math.max(...hits.map(a=>a[0]))+1;
 const hist=rows(total,i=>{
   const lengths=gaps(rows(6,k=>seq[(i+stride*k)%360]).flat());
   return rows(30,t=>(30-t)*(30-sum(lengths.map(x=>Math.max(0,x-t-1)))));
 });
 const scores=hist.map(sum),lo=Math.min(...scores);
 return {first,wait,blind,lo,hi:Math.max(...scores),total:sum(scores),first_low:scores.indexOf(lo),
    by_length:rows(30,i=>Math.min(...hist.map(x=>x[i]))),digest:hash(hist)};
}
function check(seq,report){
 for (const s of [1,6,12]) A.deepEqual(measure(seq,s),report[s]);
}
function single(){
 // Sets of physical positions are indexed by their even-turn position.
 // Each position occurs at one even time and at one odd time 29 or 31 turns away.
 const occurrences=rows(30,i=>[2*i,(2*i+31)%60]);
 let tried=0,slot=0,both=0;
 const take=[0];
 function visit(i){
   if(take.length===6){
      tried++;
      const when=take.flatMap(k=>occurrences[k]);
      if(Math.max(...gaps(when,60))>6)return;
      slot++;
      if(Math.max(...gaps(take))<=6)both++;
      return;
   }
   for(let j=i;j<=30-6+take.length;j++){take.push(j);visit(j+1);take.pop()}
 }
 visit(1);A.equal(both,0);
 return {tried,slot,both};
}
function bound(){
 const rowsHit=rows(60,()=>Array(30).fill(0));
 const residual=[1,2].map(step=>{
   let count=0;
   for(let i=0;i<60;i++){
     const slots=rows(6,j=>(i+j*step)%60);
     const x=toSet(slots.map(s=>canonical(s)*11%30));
     const g=gaps(x);
     for(let j=0;j<x.length;j++)for(let d=1;d<=g[j]-6;d++){
        count++;
        for(let t=0;t<6;t++)for(const k of slots)rowsHit[k][(x[j]+d+t)%30]++;
     }
   }
   return count;
 });
 const per_addition=Math.max(...rowsHit.flat());
 return {residual,per_addition,per_slot:Math.ceil(sum(residual)/per_addition)};
}
function patterns(){
 const out=[];
 for(let a=0;a<4;a++)for(let b=a+1;b<4;b++)for(let u=1;u<30;u++)for(let v=1;v<30;v++){
    const add=[0,0,0,0];add[a]=u;add[b]=v;
    let good=true;
    for(let i=0;i<4&&good;i++)for(const step of [1,2]){
      const x=rows(6,k=>i+step*k).flatMap(t=>{
        const p=canonical(t)*11%30;
        return [p,(p+add[t%4])%30];
      });
      if(Math.max(...gaps(x))>6){good=false;break}
    }
    if(good)out.push(add);
 }
 return out.sort((x,y)=>{for(let i=0;i<4;i++)if(x[i]!==y[i])return x[i]-y[i];return 0});
}
function decode(){
 const {base,plus}=doc;
 const seq=rows(360,i=>{
   const group=i%6,t=Math.floor(i/6);
   const main=(base[group]+15*(t&1)+11*Math.floor(t/2))%30,delta=plus[group][t%4];
   return delta?[main,(main+delta)%30]:[main];
 });
 let calls=0,total_bytes=0;
 const digest=hash(seq.map(x=>{
    const line=[];
    let dst=0;
    for(let j=0;j<30;j++){
       const parts=[[0,pad],[pad+body,pad],...x.map(n=>[pad+unit*((n+j)%30),unit])];
       for (const [src,count] of parts){line.push([j,src,dst,count]);dst+=count;calls++}
    }
    total_bytes+=dst;
    return hash(line);
 }));
 const double_per_marker=rows(12,r=>seq.filter((w,i)=>i%12===r&&w.length===2).length);
 A.deepEqual(double_per_marker,Array(12).fill(15));
 A.deepEqual(doc.layout,{calls,total_bytes,mean:total_bytes/360,extra_mean:total_bytes/360-60*pad-body,
      max_page:62*pad+2*body,double_per_marker,digest});
 return seq;
}
function run(){
 const proof={single:single(),addition:bound(),phase4:patterns()};
 A.deepEqual(doc.proof,proof);
 A.equal(proof.addition.per_slot,30);
 for(const x of doc.plus)A(proof.phase4.some(p=>JSON.stringify(x)===JSON.stringify(p)));
 for(const n of [112,119,123])for(const m of [1,3,6])check(original(m,n),doc.previous[n+'-'+m]);
 check(decode(),doc.summary);
 for(const i of [1,6,12]){
   const m=doc.summary[i];
   for(const p of [112,123]){
     const prev=doc.previous[p+'-1'][i];
     A(m.lo>=prev.lo && m.by_length.every((x,k)=>x>=prev.by_length[k]));
   }
   A(m.wait<=doc.previous['123-1'][i].wait && !m.blind);
 }
 A.equal(doc.measurements,false);A.equal(doc.score_credit,0);
 console.log('R128 cyclic gaps and witnesses',proof.single,proof.addition,doc.layout.calls);
}
if(require.main===module)run();
