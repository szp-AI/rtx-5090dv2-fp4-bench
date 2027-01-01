'use strict';
const a=require('node:assert/strict');
const keys='invalid other_code nonfinite negative new_bad main_bad peer_bad elsewhere_bad'.split(' ');
const extra=['a','b'].flatMap(z=>keys.map(x=>z+'_'+x));
function decode(rows,n,detail){
 a(Number.isInteger(n)&&n>0&&typeof detail==='boolean');a.equal(n,rows.length);
 const ok=[],mask_counts=[0,0,0,0],reasons=[Array(8).fill(0),Array(8).fill(0)],main_affected=[0,0];
 const lost=new Set;
 let last=-1n,streak=0,longest=0;
 rows.forEach((r,k)=>{
   a.equal(r.length,detail?24:8);
   const [i,x,t,span]=r;
   a.equal(i,k);a([x,t,span].every(v=>typeof v==='bigint'));
   a(t>last && x<5000000000n && x>-5000000000n && span>=0n && (i||!t));last=t+span;
   const invalid=[];
   if(detail)for(const b of [0,1]){
     const s=r.slice(8+b*8,16+b*8);
     a(s.every(v=>Number.isSafeInteger(v)&&v>=0&&v<2**32));
     const [bad,other,nonfinite,negative,fresh,main,peer,els]=s;
     a.equal(main+peer+els,bad+other+nonfinite+negative);
     a(fresh<=main+peer+els&&(i||!fresh));
     invalid[b]=main+peer+els>0;
     s.forEach((v,j)=>reasons[b][j]+=v);
     if(main)main_affected[b]++;
   }
   const id=(invalid[0]?1:0)+(invalid[1]?2:0);
   mask_counts[id]++;
   if(id){
     a.deepEqual(r.slice(4,8),Array(4).fill(null));
     lost.add(i);longest=Math.max(longest,++streak);
   }else{
     a(r.slice(4,8).every(x=>Number.isSafeInteger(x)&&x>=0&&x<1e11));
     streak=0;ok.push(r.slice(0,8));
   }
 });
 let touched=0;
 for(let i=0;i+6<n;i+=6)if(rows.slice(i,i+7).some(r=>lost.has(r[0])))touched++;
 return [ok,{boundaries:n,invalid:lost.size,mask_counts,reasons,main_affected,longest,periods_touched:touched}];
}
module.exports={decode,extra};
