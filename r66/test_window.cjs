'use strict';
// Exhaustive short series and explicit counterexamples. Does not access a GPU.
const assert=require('node:assert/strict');
const {allWidths,recalc}=require('./window.cjs');
const {intervalBound,count}=require('./ranges.cjs');
const ops=70093866270720n,goal=3352n;
const ps=Number(ops/goal);
const ticks=[0,ps,ps+1,33000000000];
let trials=0;
function brute(a,b){
 let max=0,hit=[0,0,0,0];
 for(let j=0;j<a.length;j++){
   for(let i=0;i<=j;i++){
     const k=j+1-i,t=a[j]-b[i];
     if(BigInt(t)*goal<=BigInt(k)*ops)max=Math.max(max,k);
     for(let h=0;h<4;h++)if(t<=ticks[h])hit[h]=Math.max(hit[h],k);
   }
 }
 for(let h=0;h<4;h++)assert.equal(count(a,b,ticks[h]),hit[h]);
 return {most_credited_launches:max,maximum_goal_ns:Number((BigInt(max)*ops+3351999n)/3352000n)};
}
for(let n=1;n<=7;n++){
 for(let code=0;code<4**n;code++){
   const v=Array.from({length:n},(_,j)=>ticks[(code>>>(2*j))&3]);
   const sum=[0],start=[],end=[];
   for(const x of v)sum.push(sum.at(-1)+x);
   assert.deepEqual(allWidths(sum),brute(sum.slice(0,-1),sum.slice(1)));
   for(let j=0;j<n;j++){
     start.push(sum[j]);
     end.push(sum[Math.min(n,j+3)]+1);
   }
   assert.deepEqual(intervalBound(start,end),brute(start,end));
   trials++;
 }
}
assert.equal(trials,21844);
assert.throws(()=>recalc(1e12,[[0,5e11,1e12],[6e11,5e11,1e12]]));
assert.throws(()=>intervalBound([20,19],[28,32]));
assert.throws(()=>intervalBound([20,21],[29,26]));
assert.throws(()=>intervalBound([0,1],[0,0]));
const z=recalc(1e12,Array.from({length:32},(_,i)=>[i*31e9,30e9,(i+1)*31e9]));
assert.equal(z.durations.at(-1).local,32);assert.equal(z.upper_bound.most_credited_launches,6);
const {clockReadings}=require('./ranges.cjs');
const times=[[10,110],[210,310],[1000000210,1000000410],[1000000460,1000000510]];
const value={us:[0,0,1000000,1000001],ns:[0,0,900000000,900000000],rc:[0,0,0,0],types:[3,3,3,3]};
function apply(test={},t=times){
 const v={...value,...test};
 return clockReadings({version:'clock-field-bracket/1',times:t,values:{sw_power:v,sw_thermal:structuredClone(v)}}).sw_power;
}
assert.equal(apply().inner_ns,900000000);
assert.equal(apply({ns:[0,0,0,0]}).outer_ns,0);
assert.equal(apply({us:[0,0,990000,1000001]}).status,'inconsistent');
assert.equal(apply({ns:[0,0,900000000,890000000]}).status,'inconsistent');
assert.equal(apply({ns:[0,0,1000100000,1100000000]}).status,'inconsistent');
assert.throws(()=>apply({ns:[0,true,0,0]}));
assert.throws(()=>apply({rc:[0,0,0,1]}));
assert.throws(()=>apply({types:[3,5,2,3]}));
assert.throws(()=>apply({},times.slice().reverse()));
const absent={types:[null,null,null,null],rc:[3,3,3,3]};
const both=clockReadings({version:'clock-field-bracket/1',times,values:{sw_power:absent,sw_thermal:value}});
assert.equal(both.sw_power.status,'unavailable');
assert.equal(both.sw_thermal.inner_ns,900000000);
console.log('Clock policy examples include zero, missing and inconsistent data.');
console.log('Synthetic service and host families',trials,'each. Direct checks passed.');
