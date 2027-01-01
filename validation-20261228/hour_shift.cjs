'use strict';
// Directly count feasible endpoints at all changes of the common origin.
// The input receipt filter and the projection are independent of Python.
const fs=require('node:fs'),a=require('node:assert/strict'),path=require('node:path');
const lib=fs.existsSync(path.join(__dirname,'clock_span.cjs'))?__dirname:path.join(__dirname,'../public');
const {projection}=require(path.join(lib,'clock_span.cjs'));
const {ledger}=require(path.join(lib,'receipt_resolution.cjs'));
const U=1e7,H=3600*U,N=72*H;
function bounds(rows,s,t,e,r){
 const marks=new Set([0,r]);
 let guaranteed=0,check=[];
 for(const [x,y] of rows){
    const l=x-e,h=y+e;
    if(l>t+r||h<=s)continue;
    if(l>s+r&&h<=t){++guaranteed;continue}
    check.push([l,h]);
    for(const p of [l-t,h-t,l-s,h-s])if(p>=0&&p<=r)marks.add(p);
 }
 const result=[Infinity,0];
 for(const offset of marks){
    const left=s+offset,right=t+offset;
    let low=guaranteed,high=guaranteed;
    for(const [l,h] of check){
       if(l>left&&h<=right)low++;
       if(l<=right&&h>left)high++;
    }
    result[0]=Math.min(low,result[0]);result[1]=Math.max(high,result[1]);
 }
 return result;
}
function verify(w){
 const {clock,stamps}=ledger(w);
 a.equal(clock.unit,U);a.equal(clock.duration*U,N);
 const {map,elapsed}=projection(clock.events.map(v=>[v.old,v.new]),N);
 const all=stamps.map(t=>map(t*U));
 a.equal(all.length,8098);a(all.every(([l,h])=>h>=l&&h-l<H-2*U));
 const original=Array(72).fill(0),adj=Array(73).fill(0),moves=[0,0,0];
 for(const [i,s] of stamps.entries()){
    const w=Math.ceil(s/3600)-1,k=Math.ceil(all[i][0]/H)-1;
    a(w>=0&&w<72&&k>=0&&k<=72);
    original[w]++;adj[k]++;
    if(k!==w)moves[Math.trunc(w/24)]++;
 }
 const sum=x=>x.reduce((t,u)=>t+u,0),range=x=>[Math.min(...x),Math.max(...x)];
 const days=moves.map((m,i)=>{
   const x=original.slice(i*24,24*i+24),y=adj.slice(i*24,24*i+24);
   const hist=new Map;
   y.forEach((a,j)=>hist.set(a-x[j],(hist.get(a-x[j])||0)+1));
   return {original:sum(x),corrected:sum(y),moved:m,logged_range:range(x),elapsed_range:range(y),
           changes:[...hist].sort((a,b)=>a[0]-b[0])}
 });
 a.deepEqual(days.map(s=>s.corrected),[2654,2697,2746]);
 a.equal(adj[72],1);
 // Find the first accepted change by bisection, without using the closest timestamp.
 let x=0,y=U;
 const change=v=>bounds(all,0,N,v,U)[1]>8097;
 a(!change(x)&&change(y));
 while(x+1<y){let j=Math.trunc((x+y)/2);if(change(j))y=j;else x=j}
 const tests=[[0,0],[U,0],[0,U],[x,U],[y,U],[U,U]].map(([e,r])=>{
   let result={extra_ticks:e,origin_ticks:r,all:bounds(all,0,N,e,r),changeable_ends:0,ambiguous_hours:0,
               range_hour:[Infinity,0],days:[]};
   for(let k=1;k<=72;k++){
      const t=k*H;
      const [a,b]=bounds(all,t-H,t,e,r);
      result.range_hour=[Math.min(result.range_hour[0],a),Math.max(result.range_hour[1],b)];
      result.ambiguous_hours+=Number(a!==b);
      const [u,v]=bounds(all,0,t,e,r);
      result.changeable_ends+=Number(u!==v);
      if(k%24===0)result.days.push(bounds(all,t-24*H,t,e,r))
   }
   return result
 });
 const report={schema:'clock-hour-boundaries-1',events:clock.events.length,tick_hz:U,elapsed_ticks:elapsed,received:sum(original),
   adjusted:sum(adj.slice(0,72)),moved:sum(moves),reclassified:original.filter((n,i)=>n!==adj[i]).length,
   extra_to_reenter:y,min_symmetric_ticks:Math.ceil(y/2),days,bounds:tests,pool:null};
 a.deepEqual(report,JSON.parse(fs.readFileSync(path.join(__dirname,'hour_shift.json'))));
 return report;
}
function exercise(){
 let count=0;
 for(let a1=0;a1<6;a1++)for(let a2=a1;a2<6;a2++){
   for(let b1=0;b1<6;b1++)for(let b2=b1;b2<6;b2++)
   for(const pad of [0,1])for(const shift of [0,1,2])for(const [s,t] of [[0,1],[1,3],[0,5],[3,4]]){
      let low=3,high=-1;
      for(let p=a1-pad;p<=a2+pad;p++)for(let q=b1-pad;q<=b2+pad;q++)for(let u=0;u<=shift;u++){
         const value=Number(p>s+u&&p<=t+u)+Number(q>s+u&&q<=t+u);
         low=Math.min(value,low);high=Math.max(value,high);
      }
      a.deepEqual(bounds([[a1,a2],[b1,b2]],s,t,pad,shift),[low,high]);
      count++;
   }
 }
 return count;
}
if(require.main===module){
 console.log('Exhaustive cases',exercise());
 if(process.argv[2]!=='--test'){
    const v=verify(process.argv[2]);console.log('From clock labels to elapsed time',v.received,v.adjusted,v.moved,v.reclassified);
 }
}
module.exports={verify,bounds,exercise};
