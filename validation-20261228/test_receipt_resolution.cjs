'use strict';
const {sweep,count}=require('./receipt_resolution.cjs');
const fs=require('node:fs'),a=require('node:assert/strict');
const list=fs.readFileSync(0,'utf8').trim().split(/\r?\n/);
a(list.length>=10000);
let ctr=0;
for(const row of list){
 const [x,y,w,c,v]=JSON.parse(row);
 a.equal(sweep(x,y,BigInt(w),BigInt(c)).best(0),v);
 if(w===1&&c===1){
   for(let width=1;width<=5;width++){
     const L=x.map(t=>2*t-1),R=y.map(t=>2*t+1);
     let best=0;
     for(let s=0;s<=10-width;s++){
        const tally=L.filter((t,i)=>s<t&&s+width>=R[i]).length;
        best=Math.max(best,tally);
     }
     a.equal(count(L,R,width,10),best);ctr++;
   }
 }
}
for(const f of [()=>sweep([1],[2,3]),()=>sweep([2,1],[3,5]),()=>sweep([1],[1],3n,0n),()=>sweep([false],[2])])a.throws(f);
console.log(list.length,'subset fixtures plus',ctr,'bounded windows and 4 guards');
