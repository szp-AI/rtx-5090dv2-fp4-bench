'use strict';
// Reconstruct order independently from the step sequence. Check rational
// certificates by summing categories, without solving normal equations.
const assert=require('node:assert/strict');
const [p,s,proofs]=JSON.parse(require('node:fs').readFileSync(0));
const seen=new Set();
let plan='';
for(const row of p){
  const f=[];
  for(let i=0;i<3;i++){
    let j=i;
    for(const step of [0,1,-2,3,-4,5]){
      j=(j+step+6)%6;
      f.push(row[j]);
    }
  }
  const block=f.join('')+f.reverse().join('');
  const adj=new Set();
  for(let k=0;k<36;k++){
    if(k%6)adj.add(block.slice(k-1,k+1));
    if(k%6>=2)seen.add(block[k-2]+block[k]);
  }
  assert.equal(adj.size,30);
  plan+=block;
}
assert.equal(plan,s);
assert.equal(s.length,216);
for(let k=2;k<216;k++)assert.notEqual(s[k],s[k-2]);
let count=0;
assert.equal(proofs.length,16);
proofs.forEach(([idx,cert],n)=>{
  const inter=n&1,cut=n&2,d=(n>>2)&1,start=(n>>3)*108;
  const rows=[],ids=[];
  for(let k=start;k<start+108;k++){
    const i=Math.floor(k/36),j=k%18;
    if(Math.floor(k/18)%2!==d||(cut?j%6:j)<2)continue;
    rows.push([i,j,(inter?i*100:0)+10*Number(s[k-2])+Number(s[k-1]),Number(s[k])]);
    ids.push(k);
  }
  assert.deepEqual(idx,ids);
  const cols=[];
  for(let t=0;t<4;t++){
    for(const v of [...new Set(rows.map(r=>r[t]))].sort((a,b)=>a-b))
      cols.push(rows.flatMap((r,k)=>r[t]===v?[k]:[]));
  }
  let q=0;
  for(let a=0;a<6;a++)for(let b=a+1;b<6;b++){
    const [w,[den,z]]=cert[q++];
    const pred=rows.map(()=>0n);
    assert.equal(z.length,cols.length);
    cols.forEach((c,t)=>c.forEach(k=>pred[k]+=BigInt(z[t])));
    if(w===null){
      assert(pred.every(x=>x===0n)&&BigInt(z.at(a-6))!==BigInt(z.at(b-6)));
    }else{
      const nn=w[1].map(BigInt),dd=BigInt(w[0]);
      assert(nn.length===rows.length&&dd>0n&&BigInt(den)>0n);
      assert(pred.every((x,i)=>x*dd===nn[i]*BigInt(den)));
      cols.forEach((c,t)=>{
        const j=t+6-cols.length;
        assert.equal(c.reduce((v,i)=>v+nn[i],0n),j===a?dd:j===b?-dd:0n);
      });
      if(inter&&a===0&&b===4){
        // A direct time difference minus the mean of two reversed controls.
        assert(!cut);
        const j=d?5:7,sign=start===0?1n:-1n;
        assert(idx.every((k,i)=>{
          const role=Math.floor(k/36)%3===0?2n:-1n;
          const pos=k%18===j?1n:k%18===j+8?-1n:0n;
          return nn[i]*2n===sign*role*pos*dd;
        }));
      }
    }
    count++;
  }
});
console.log(JSON.stringify([seen.size,count]));
