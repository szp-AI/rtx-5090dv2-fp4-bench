"use strict";
// Search the tap1 offsets without changing any position equality, slot or marker.
const assert=require("node:assert/strict");
const Q=[0,25,20,3,28,23,15,10,5,18,13,8];
const list=(n,fn)=>Array.from({length:n},(_,i)=>fn(i));
const val=list(365,i=>(Q[i%12]+Math.floor(i/12))%30);
const starts=list(360,i=>val.slice(i,i+6));
const sets=[...new Map(starts.map(row=>[row.slice().sort((a,b)=>a-b).join(","),row])).values()];
// pi maps phase values to physical offsets. Search the inverse, in circular offset order.
// A gap of at least two means that two neighbors must never occur in one six-job set.
// A gap of at most seven means that any seven consecutive offsets meet every such set.
const follow=list(30,i=>list(30,j=>j).filter(j=>!sets.some(x=>x.includes(i)&&x.includes(j))));
const bits=list(30,i=>sets.reduce((a,row,j)=>row.includes(i)?a|(1n<<BigInt(j)):a,0n));
const all=(1n<<BigInt(sets.length))-1n;
const paths=[];
function segments(v,used,met){
  if(v.length===7){
    if(met===all&&v[1]<=15)paths.push(v.slice());
    return;
  }
  for(let j of follow[v.at(-1)])if(!(used&(1<<j))){
    v.push(j);segments(v,used|(1<<j),met|bits[j]);v.pop();
  }
}
segments([0],1,bits[0]);
assert.equal(paths.length,524);
// The family of six-job sets is closed under translations and reflection.
const signature=new Set(sets.map(x=>x.slice().sort((a,b)=>a-b).join(",")));
for(let v of sets)for(let x of [v.map(j=>(j+1)%30),v.map(j=>(30-j)%30)])
  assert.ok(signature.has(x.sort((a,b)=>a-b).join(",")));
const index=new Map();
function key(v){return v.reduce((n,x)=>30*n+(30+x-v[0])%30,0)}
for(let v of paths)for(let w of [v,v.map(i=>(30-i)%30)]){
  const k=key(w.slice(0,6));
  if(!index.has(k))index.set(k,new Set());
  index.get(k).add(w[6]);
}
// Each gap g contributes sum_{k=1}^{g-1} (31-k)(g-k) missed bursts.
const loss=list(31,g=>g*(g-1)*(92-g)/6);
function missed(mask){
  let last=mask&-mask,end=Math.clz32(last),prev=end,ans=0;
  mask-=last;
  while(mask){
    last=mask&-mask;mask-=last;
    let now=Math.clz32(last);ans+=loss[prev-now];prev=now;
  }
  return ans+loss[30+prev-end];
}
let count=0,best;
function visit(v,used){
  if(v.length===36){
    count++;
    const map=list(30,i=>v.indexOf(i));
    let worst=0,sum=0;
    for(let six of starts){
      let mask=0;
      for(let k of six)mask|=1<<map[k];
      let n=missed(mask);
      worst=Math.max(worst,n);sum+=n;
    }
    if(!best||worst<best.worst||(worst===best.worst&&sum<best.sum))best={map,worst,sum};
    return;
  }
  for(let step of index.get(key(v.slice(-6)))||[]){
    let u=(v.at(-6)+step)%30;
    if(v.length<30?used&(1<<u):u!==v[v.length-30])continue;
    v.push(u);visit(v,used|(1<<u));v.pop();
  }
}
for(let v of paths)visit(v.slice(),v.reduce((b,x)=>b|(1<<x),0));
assert.equal(count,49152);
assert.equal(best.worst,1923);
assert.equal(best.sum,666108);
assert.deepEqual(best.map,[0,1,3,6,7,9,12,14,15,18,20,21,23,26,27,29,2,4,5,8,10,11,13,16,17,19,22,24,25,28]);
console.log("Normalized tap1 circular paths",count,"worst-case hits",13950-best.worst);
