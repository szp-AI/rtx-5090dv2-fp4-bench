'use strict';
// Independent template, categorical sums and exact integer proofs.
const assert=require('node:assert/strict');
const [s,proofs]=JSON.parse(require('node:fs').readFileSync(0));
const p=['012345','245130','530412','124053','453201','301524'];
const half='015243120354231405';
const row=half+[...half].reverse().join('');
assert.equal(s,p.map(q=>[...row].map(i=>q[i]).join('')).join(''));
const keys=new Set(), good=new Map();
let count=0;
for(const [g,d,cut,inter,idx,cert] of proofs){
  assert.match(g.join(''),/^[0-5]{3}$/);
  assert(g[0]<g[1]&&g[1]<g[2]&&[0,1].includes(d));
  assert.equal(typeof cut,'boolean');
  assert.equal(typeof inter,'boolean');
  if(inter)assert(!cut&&['012','345'].includes(g.join('')));
  const key=[g.join(''),d,+cut,+inter].join('/');
  assert(!keys.has(key));
  keys.add(key);
  const records=[],offsets=[];
  for(let k=0;k<216;k++){
    const x=Math.floor(k/36),j=k%18;
    if(!g.includes(x)||Math.floor(k/18)%2!==d||(cut?j%6:j)<2)continue;
    records.push([x,j,(inter?100*x:0)+10*Number(s[k-2])+Number(s[k-1]),Number(s[k])]);
    offsets.push(k);
  }
  assert.deepEqual(offsets,idx);
  const fields=[];
  for(let col=0;col<4;col++){
    const levels=Array.from(new Set(records.map(r=>r[col]))).sort((a,b)=>a-b);
    for(const level of levels)fields.push(records.flatMap((r,k)=>r[col]===level?[k]:[]));
  }
  const ok=new Set();
  let n=0;
  for(let l=0;l<6;l++)for(let r=l+1;r<6;r++){
    const [w,[den,nums]]=cert[n++];
    const a=BigInt(den),v=nums.map(BigInt);
    assert(a>0n&&v.length===fields.length);
    const pred=records.map(()=>0n);
    fields.forEach((indices,i)=>indices.forEach(k=>pred[k]+=v[i]));
    if(w===null){
      assert(pred.every(x=>x===0n)&&v.at(l-6)!==v.at(r-6));
    }else{
      const b=BigInt(w[0]),z=w[1].map(BigInt);
      assert(b>0n&&z.length===records.length);
      assert(pred.every((x,k)=>x*b===z[k]*a));
      fields.forEach((indices,i)=>{
        const j=i-fields.length+6;
        const sum=indices.reduce((t,k)=>t+z[k],0n);
        assert.equal(sum,j===l?b:j===r?-b:0n);
      });
      ok.add(10*l+r);
    }
    count++;
  }
  assert.equal(n,cert.length);
  if(inter)assert.equal(ok.size,0);
  else good.set(key,ok);
}
assert.equal(keys.size,84);
const orig=['q0',0,2,10,21,23],solutions=[];
for(let mask=1;mask<64;mask+=2){
  const x=[],y=[];
  for(let j=0;j<6;j++)(mask&(1<<j)?x:y).push(j);
  if(x.length!==3)continue;
  const matches=arms=>[[0,2],[21,23],[0,10]].map(pair=>{
    const [l,r]=pair.map(a=>arms.indexOf(a)).sort((a,b)=>a-b);
    return [x,y].every(g=>[0,1].every(d=>[0,1].every(c=>
      good.get([g.join(''),d,c,0].join('/')).has(10*l+r))));
  });
  assert(!matches(orig).slice(0,2).every(Boolean));
  for(let a=1;a<6;a++)for(let b=0;b<a;b++){
    const v=orig.slice();
    [v[a],v[b]]=[v[b],v[a]];
    if(matches(v).every(Boolean))solutions.push([x.join(''),v]);
  }
}
assert.equal(solutions.length,1);
assert.equal(solutions[0][0],'012');
console.log(JSON.stringify([keys.size,count,solutions[0][1]]));
