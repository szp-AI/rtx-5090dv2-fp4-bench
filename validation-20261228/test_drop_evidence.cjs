'use strict';
const a=require('node:assert/strict'),{decode}=require('./drop_evidence.cjs'),{study}=require('./side_pairs.cjs');
const fs=require('node:fs'),crypto=require('node:crypto');
function frame(mask){
 return Array.from({length:25},(_,i)=>{
   const cols=Array(16).fill(0),bad=Boolean(mask&(1<<i));
   if(bad)for(const n of [[0],[8],[0,8]][i%3]){
     cols[n+i%4]=3;cols[n+4]=i?1:0;cols[n+5+(i%3)]=3;
   }
   return [i,0n,BigInt(i)*5000000000n,1000n,...(bad?Array(4).fill(null):[91e6,1e6,91e6,1e6]),...cols]
 })
}
function test(){
 const h=crypto.createHash('sha256');
 const api=Array.from({length:5},(_,i)=>({n:i,ok:1,pool_online:1,utc_ns:BigInt(i)*30000000000n,
  mono_ns:BigInt(i)*30000000000n,finished_ns:BigInt(i)*30000000000n+17n,
  uptime:i,accepted:i,invalid:0,hps:250000000000000,share_work:2n**53n}));
 for(let mask=0;mask<8192;mask++){
   const [clean,q]=decode(frame(mask),25,true);
   const blocks=[0,6,12,18].map(i=>Number(!(mask&(127<<i))));
   const result=study(clean,api,0,0,4);
   a.equal(result.valid,blocks.reduce((s,v)=>s+v));
   a.equal(result.rejected.counters,q.periods_touched);
   a.equal(result.A.low.stable,Number(!mask));
   h.update(JSON.stringify([mask,blocks,q.mask_counts,q.longest,q.reasons,q.main_affected])+'\n');
 }
 let tests=0;
 function refuse(m,row,k,x){let v=frame(m);v[row][k]=x;a.throws(()=>decode(v,25,true));tests++}
 for(let i=4;i<8;i++){
   refuse(0,5,i,null);refuse(32,5,i,0);refuse(0,0,i,1e11);refuse(0,24,i,-1);
 }
 for(let i=8;i<24;i++){refuse(32,5,i,-1);refuse(0,2,i,null);refuse(0,23,i,1)}
 for(const [r,i,x] of [[0,0,11],[1,2,1000n],[0,12,1],[3,3,-1n],[5,1,5000000000n],[0,2,1n]])refuse(1,r,i,x);
 return [h.digest('hex'),8192,tests]
}
if(require.main===module){
 const data=test();
 if(process.argv[2]==='--pipe')a.deepEqual(data,JSON.parse(fs.readFileSync(0)));
 console.log(...data);
}
module.exports={test};
