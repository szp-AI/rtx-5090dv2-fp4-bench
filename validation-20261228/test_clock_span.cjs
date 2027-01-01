'use strict';
const a=require('node:assert/strict'),x=require('./clock_span.cjs'),u=1e7;
function test(){
 const c=x.projection([[6*u,4*u],[8*u,10*u]],16*u);
 a.deepEqual(c.map(4*u),[4*u,7*u,2]);a.deepEqual(c.map(12*u),[12*u,13*u,1]);
 a.throws(()=>c.map(8.5*u));a.throws(()=>x.projection([[2,5],[4,9]],20));
 const values=[];
 for(let i=0;i<5;i++)for(let j=i;j<5;j++)values.push([i,j]);
 let n=0,cases=0;
 for(const s of values)for(const t of values)for(const r of values){
   const pair=[s,t,r],lower=[s[0],t[0],r[0]].sort(),upper=[s[1],t[1],r[1]].sort();
   for(const [f,b]of [[lower,upper],[upper,lower]])for(let k=1;k<=3;k++){
     let expected=9;
     for(let w=1;w<=5;w++)for(let start=-1;start<5;start++){
       const j=f===lower?0:1;
       if(pair.filter(p=>p[j]<=start+w&&p[1-j]>start).length>=k)expected=Math.min(w,expected);
     }
     a.equal(x.tight(f,b,k,f===upper?pair:null),expected);n++;
   }
   for(let w=5;w<=7;w++){
     let min=0,max=0;
     for(let k=-3;k<=4;k++){
       min=Math.max(min,pair.filter(([l,r])=>k<l&&r<=k+w).length);
       max=Math.max(max,pair.filter(([l,r])=>k<r&&l<=k+w).length);
     }
     a.equal(x.maximize(upper,lower,w,-3,4),min);a.equal(x.maximize(lower,upper,w,-3,4),max);cases++;
   }
 }
 return [n,cases];
}
console.log('Shuffled clock envelopes and endpoint checks',test());
