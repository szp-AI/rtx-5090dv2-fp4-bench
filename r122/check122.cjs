"use strict";
// Build the possible joins one name at a time. Project to aggregate counts only after the joins.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
function combinations(target,other){
  let bag=new Set(["0,0,0,0,0,0,0,0,0,0"]);
  for(let s=0;s<target+other;s++){
    let next=new Set();
    for(let t of bag){
      const v=t.split(",").map(Number);
      for(let u of [0,1,2])for(let w of [0,1,2]){
        const bits=[u>0,w>0,u===1,w===1,u*w>0,u===1&&w===1,u>0,w>0,!!(u+w),u===2||w===2];
        next.add(v.map((q,i)=>q+Number(bits[i]&&(i>=6||s<target))).join(","));
      }
    }
    bag=next;
  }
  for(let k of bag){
    const [,,x,y,,j,w,z]=k.split(",").map(Number);
    if(!((x||y)&&!!x===!!w&&!!y===!!z&&!!j===!!(w&&z)))bag.delete(k);
  }
  return bag;
}
function enumerate(target,other,legal){
  let found=0,tested=0,past=0,low=0,high=0;
  // All triples (w,z,n) and intersections i including inconsistent overlaps, with all bad counts.
  let cap=target+other;
  for(let n=1;n<=cap;n++)
  for(let w=0;w<=n;w++)for(let z=n-w;z<=n;z++)
  for(let a=0;a<=Math.min(target,w);a++)for(let b=0;b<=Math.min(target,z);b++)
  for(let i=0;i<=Math.min(a,b);i++){
    let nt=a+b-i;
    if(nt>target||n-nt>other||nt>n)continue;
    for(let x=0;x<=a;x++)for(let y=0;y<=b;y++)
    for(let j=0;j<=Math.min(x,y,i);j++){
      let l=a-x,r=b-y,h=i-j;
      const shape=!!x===!!w&&!!y===!!z&&!!j===!!(x&&y)&&h<=l+r&&
        i<=w+z-n&&a-i<=n-z&&b-i<=n-w;
      for(let bad=0;bad<=n;bad++){
        tested++;
        let before=shape&&l+r-Math.min(l,r,h)<=bad;
        let after=before&&bad>=h&&bad+Math.max(j,x+y-i)<=n;
        let key=[a,b,x,y,i,j,w,z,n,bad].join(",");
        if(after!==legal.has(key))throw Error("Disagreement "+key);
        found+=Number(after);
        past+=Number(before);
        low+=Number(before&&bad<h);
        high+=Number(before&&bad+Math.max(j,x+y-i)>n);
      }
    }
  }
  assert.equal(found,legal.size);
  assert.equal(past-found,low+high);
  return {tested,found,past,low,high};
}
for(let [t,o] of [[3,2],[5,3]]){
  const v=combinations(t,o),stats=enumerate(t,o,v);
  const sum=crypto.createHash("sha256").update([...v].sort().join("\n")+"\n").digest("hex");
  const values=t===3?[18823,1167,1947,10,770,"39ec49b8f6d81789eadd6cb46ee1bbf681348cd333380d58f0ecd37854c7cecf"]
    :[456946,28290,47670,580,18800,"c04f0e5fd506919abbe237566f7691c1a50099d8036ce7ddb4de757509453f67"];
  assert.deepEqual([...Object.values(stats),sum],values);
  console.log(t,o,stats,sum);
}
