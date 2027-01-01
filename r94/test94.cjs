'use strict';
const {aggregate,summary,exact}=require('./check94.cjs');
const fs=require('node:fs'),ok=require('node:assert/strict'),eq=ok.deepStrictEqual;
const [q,d,a,b]=JSON.parse(fs.readFileSync(0));
eq(process.argv.length,2);
eq(aggregate(q),d);summary(d);
function reject(u,tests,verify){
 for(const [path,x] of tests){
    const keys=path.split('.'),k=keys.pop();let row=u;
    for(let f of keys)row=row[f];
    let old=row[k];ok.notDeepStrictEqual(old,x);
    try{row[k]=x;ok.throws(()=>verify(u),path)}finally{row[k]=old}
 }
}
eq(a.length,49);eq(b.length,34);reject(q,a,aggregate);reject(d,b,summary);
eq(aggregate(q),d);summary(d);
let v=[1n];
for(let n=0;n<=58;n++){
   for(let i=0;i<=n;i++){
     const j=n-i;
     if(i<30&&j<30){
       const bound=1n<<BigInt(n),p=2n*v.slice(0,1+Math.min(i,j)).reduce((x,y)=>x+y,0n);
       eq(exact(i,j).numerator,String(p>bound?bound:p));
     }
   }
   v=[1n,...v.slice(1).map((x,i)=>x+v[i]),1n];
}
console.log('R94 generated day pair, 900 conditional tests, rejected',a.length,b.length);
