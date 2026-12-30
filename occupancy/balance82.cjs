'use strict';
// Enumerate reduced Latin squares cell by cell. Rebuild the mirror from steps.
const assert=require('node:assert/strict');
const group=p=>{
  let s='';
  for(let i=0;i<3;i++){
    let v=i;
    for(const step of [0,1,-2,3,-4,5]){
      v=(v+step+6)%6;
      s+=p[v];
    }
  }
  return s+[...s].reverse().join('');
};
function count(s,k,w){
  let pairs=new Int32Array(36);
  for(let j=0;j<s.length;j+=w)
    for(let i=j+k;i<j+w;i++)pairs[6*s[i-k]+Number(s[i])]++;
  const other=[],same=[];
  pairs.forEach((v,i)=>(i%7?other:same).push(v));
  return [same,other.sort((a,b)=>a-b)];
}
const stages=[0,0,0,0,0], final=[];
function consider(rows){
  stages[0]++;
  const b=rows.map(r=>group(r.join(''))),s=b.join('');
  for(const [w,n] of [[6,4],[36,6]]){
    const [same,x]=count(s,2,w);
    if(same.some(Boolean)||x.some(v=>v!==n&&v!==n+2))return;
  }
  stages[1]++;
  const [diag,y]=count(s,1,36);
  if(diag.some(v=>v!==1)||y[0]!==6||y.at(-1)!==7)return;
  stages[2]++;
  const tr=new Set();
  for(const q of b)for(let j=2;j<36;j++){
    const t=q.slice(j-2,j+1);
    if(new Set(t).size===3)tr.add(t);
  }
  if(tr.size===120){stages[3]++;final.push(b);}
}
const digits=[0,1,2,3,4,5],rows=digits.map(i=>i?[i]:digits.slice());
function fill(i,j){
  if(i===6)return consider(rows);
  for(const d of digits){
    if(rows[i].includes(d)||rows.some((r,k)=>k<i&&r[j]===d))continue;
    rows[i].push(d);
    if(j===5)fill(i+1,1);else fill(i,j+1);
    rows[i].pop();
  }
}
fill(1,1);
assert.equal(final.length,1);
const options=[];
function search(prefix,left){
  if(left.length){
    for(const g of left)search(prefix+g,left.filter(v=>v!==g));
    return;
  }
  const [diag,x]=count(prefix,2,216);
  if(diag.some(Boolean))return;
  stages[4]++;
  options.push([x.at(-1),x.reduce((a,v)=>a+v*v,0),prefix]);
}
search('',final[0]);
options.sort(([a,b],[c,d])=>a-c||b-d);
const score=options[0].slice(0,2);
const winners=options.filter(([a,b])=>a===score[0]&&b===score[1]);
const sequence=[0,2,5,1,4,3].map(i=>final[0][i]).join('');
assert(winners.some(v=>v[2]===sequence));
const hist=[[1,6],[1,36],[1,216],[2,6],[2,36],[2,216],[4,216]].map(([k,w])=>{
  const [same,x]=count(sequence,k,w);
  return [k,w,same.reduce((a,v)=>a+v),x];
});
console.log(JSON.stringify({stages,score,tied:winners.length,hist,sequence}));
