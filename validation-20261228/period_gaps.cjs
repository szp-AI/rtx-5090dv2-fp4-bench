'use strict';
// Compute exact low-minus-high display differences. Independent pass by
// endpoint eligibility, with a second pass over available 5 s increments.
const a=require('node:assert/strict');
const abs=x=>x<0n?-x:x;
function reduce(num,den){
 let x=abs(num),y=den;
 while(y){const r=x%y;x=y;y=r}
 return [String(num/x),Number(den/x)];
}
function gap(l,n,h,m,x){
 a(n>0&&m>0);l=BigInt(l);h=BigInt(h);
 const sorted=x.map(t=>BigInt(t)).sort((a,b)=>Number(a-b));
 a(l>0n&&h>0n&&sorted.every(v=>v>0n));
 const diff=(p,i,q,j)=>[(l+p)*BigInt(m+j)-(h+q)*BigInt(n+i),BigInt((n+i)*(m+j))];
 function endpoint(desc){
   const seq=desc?[...sorted].reverse():sorted;
   let best=null,lp=0n;
   for(let i=0;i<=seq.length;i++){
      let hp=0n;
      for(let j=0;j<=seq.length-i;j++){
         const [num,den]=diff(lp,i,hp,j);
         if(!best||(desc?1n:-1n)*(num*best.den-best.num*den)>0n)best={num,den,i,j};
         if(j<seq.length-i)hp+=seq[seq.length-1-j];
      }
      if(i<seq.length)lp+=seq[i];
   }
   return [reduce(best.num,best.den),best.i,best.j];
 }
 return {observed:reduce(...diff(0n,0,0n,0)),minimum:endpoint(false),maximum:endpoint(true)};
}
function count(samples,states,begin,first,s,compare,consistent){
 const times=new Map(states.map(t=>[t.n,t]));a.equal(times.size,states.length);
 const pdh=new Map(samples.map(r=>[r[0],r]));
 const data={eligible:0,missing:0,status_unavailable:0,eligible_deltas:null,unused_deltas:null,comparison:null};
 let unseen=[],accepted=0,bad=0;
 function endpoints(i){
   const row=times.get(first+i);
   if(!row||row.ok!==1||!row.pool_online||abs(row.utc_ns-BigInt(begin+i*30)*1000000000n)>200000000n||
      row.finished_ns-row.mono_ns>500000000n)return null;
   return row;
 }
 for(let j=1;j<=s.periods;j++){
    const x=endpoints(j-1),y=endpoints(j);
    if(!x||!y||y.uptime<x.uptime||y.accepted<x.accepted||y.invalid<x.invalid||
       abs(y.utc_ns-x.utc_ns-y.mono_ns+x.mono_ns)>50000000n){data.status_unavailable++;continue}
    data.eligible++;accepted+=y.accepted-x.accepted;bad+=y.invalid-x.invalid;
    let intact=true;
    for(let k=j*6;k>=j*6-6;k--){
       const v=pdh.get(k);
       if(!v||abs(v[1])>200000000n||v[3]>100000000n){intact=false;break}
       if(k<j*6){
          const next=pdh.get(k+1),shift=next[2]-v[2]-5000000000n;
          if(abs(shift)>200000000n||abs(next[1]-v[1]-shift)>50000000n){intact=false;break}
       }
    }
    if(!intact)unseen.push(y.hps);
 }
 data.missing=unseen.length;
 a.equal(s.valid+data.missing,data.eligible);a.equal(data.missing,s.rejected.counters);
 if(consistent){
    const used=['accepted','invalid'].map(name=>{
       const r=['A','B'].map(side=>Object.values(s[side]).reduce((t,v)=>t+v[name],0));
       a.equal(r[0],r[1]);return r[0];
    });
    data.eligible_deltas=[accepted,bad];data.unused_deltas=[accepted-used[0],bad-used[1]];
    a(data.unused_deltas.every(v=>v>=0));
 }
 if(compare){
    a(s.enough&&consistent);data.comparison={};
    for(const k of ['A','B']){
      let [l,h]=[s[k].low,s[k].high];a(Math.min(l.periods,h.periods)>=10);
      data.comparison[k]=gap(l.hps,l.periods,h.hps,h.periods,unseen);
    }
 }
 return data;
}
module.exports={gap,count};
