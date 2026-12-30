'use strict';
// Count missed intervals from each gap between reads, independently of interval simulation.
const ok=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const h=require('./check112.cjs'),q=h.verify();
function summary(m){
 const data=Array.from({length:6},(_,r)=>h.strips(r,m));
 let longest=0;
 function misses(gaps,z){return gaps.reduce((n,t)=>n+Math.max(0,t+1-z),0)}
 function gaps(x){
    const a=[-1,...new Set(x.toSorted((a,b)=>a-b)),30];
    return a.slice(1).map((v,i)=>v-a[i]-1)
 }
 let single=[],all=[];
 for(let g=0;g<30;g++){
    const a=data.map(turn=>turn.flatMap((blocks,i)=>blocks.includes(g)?[i]:[]));
    single.push(...a.flatMap(gaps));all.push(...gaps(a.flat()));
 }
 longest=Math.max(...single);
 let once=0,detected=0,repeated=0,repeat_detected=0,histogram=[];
 for(let z=1;z<=30;z++){
   const n=(31-z)*30,r=6*n;
   const e=r-misses(single,z),v=n-misses(all,z);
   histogram.push([z,r,e,n,v]);once+=r;detected+=e;repeated+=n;repeat_detected+=v;
 }
 return {histogram,longest_missed:longest,once,detected,repeated,repeat_detected};
}
function recover(m){
 const src=Buffer.alloc(q.output_bytes+2*q.guard,0x96),a=Buffer.alloc(h.sizes(m),0x69);
 const offsets=[0,q.guard-1,src.length-q.guard,src.length-1,q.guard,q.guard+q.returned_prefix_bytes];
 const flip=()=>{for(const i of offsets)src[i]^=1};
 flip();
 let restored=false;
 const seq=h.schedule(0,m);
 for(const [step,s,d,len] of seq){
    if(step!==0&&!restored){flip();restored=true}
    src.copy(a,d,s,s+len);
 }
 function errors(buffer){
    let n=0;for(let k=buffer.indexOf(0x97);k>=0;k=buffer.indexOf(0x97,k+1))n++;
    ok.equal(buffer.indexOf(0x69),-1);return n;
 }
 let hits=errors(a);
 for(const [step,s,d,len] of seq)if(!step)src.copy(a,d,s,s+len);
 return {guard_positions:4,interior_positions:2,guard_hits:4,interior_hits:hits-4,final_hits:errors(src),delayed_hits:errors(a)};
}
const table=JSON.parse(fs.readFileSync(path.join(__dirname,'fault112.json')));
ok.equal(table.layout,h.sha(fs.readFileSync(path.join(__dirname,'layout112.json'))));
ok.equal(table.device,false);ok.equal(table.phases,30);ok.equal(table.rotations,6);
ok.equal(table.invalid_schedules,141);
for(const k of [0,1,3,6]){
   ok.deepEqual(summary(k),table.spans[k]);ok.deepEqual(recover(k),table.memory[k]);
}
console.log('Check CPU intervals and recovered markers',Object.values(table.spans).map(v=>v.detected));
