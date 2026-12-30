'use strict';
// Independent recurrence for every ordinary group, including its true prefix.
const assert=require('node:assert/strict');
const [layouts,tests,selected,fragile]=JSON.parse(require('node:fs').readFileSync(0));
const blocks=new Map(),all=[];
for(let i=0;i<3;i++)for(let k=0;k<3;k++)for(let j=0;j<8;j++)all.push((i+k+j)%8);
const orders=['012','021','102','120','201','210'];
orders.forEach((order,i)=>[...order].map(Number).forEach((h,r)=>{
  const group=[];
  const step=[1,3,5,7][(i+h)%4];
  for(let t=0;t<8;t++){
    let arm=(i+h*3+t*step)%8;
    for(const inc of [0,1,-2,3,-4,5,-6,7]){
      arm=(arm+step*inc+64)%8;
      const hist=all.at(-2)*8+all.at(-1);
      group.push([i,t,group.length%8,r,arm,hist]);
      all.push(arm);
    }
  }
  blocks.set(i*1000+64*2**h,group);
}));
const plain=Array.from({length:6},(_,i)=>blocks.get(1000*i+64)).flat();
assert.equal(new Set(plain.filter(r=>r[2]>=2).map(r=>(r[5]>>3)*8+r[4])).size,32);
const score=Array(64).fill(0);
for(const r of plain)score[r[5]]+=[7,3,-10,0,0,0,0,0][r[4]];
for(const [base,ref,x,y,wins,omit] of tests){
  const acc=Array.from({length:8},()=>[0,...[6,8,8,3].map(n=>Array(n).fill(0))]);
  for(const r of plain){
    const v=base+1000*Math.sign(score[r[5]]),a=acc[r[4]];
    a[0]+=v;
    for(let i=0;i<4;i++)a[i+1][r[i]]+=v;
  }
  const a=acc[2],b=acc[ref];
  assert.equal(a[0],x);assert.equal(b[0],y);
  assert.equal(a[1].filter((v,i)=>v<b[1][i]).length,wins);
  const ratios=a.slice(1).flatMap((row,k)=>row.map((v,j)=>(y-b[k+1][j])/(x-v)));
  assert(Math.abs(Math.min(...ratios)-omit)<1e-10&&omit>1&&wins>=5);
  assert(y*100000>=x*102244&&70093866270720n*48n>=23117824n*BigInt(x)*100n);
}
function records(side,width,cut){
  return side.flatMap(i=>blocks.get(i*1000+width).filter((r,k)=>(cut?k%8:k)>=2));
}
// Eliminate within-history intercepts by consecutive differences, then
// compare two ranks modulo a prime. Python checks the cycle rank over Q.
const P=1000003;
function rank(rows,n){
  const pivots=new Map();
  for(const a of rows.map(q=>q.slice(0,n))){
    for(let j=0;j<n;j++){
      if(!a[j])continue;
      if(!pivots.has(j)){pivots.set(j,a);break;}
      const b=pivots.get(j),m=a[j];
      for(let k=j;k<n;k++)a[k]=(a[k]*b[j]-m*b[k])%P;
    }
  }
  return pivots.size;
}
function diff(rows,missing){
  const prev=new Map(),out=[];
  for(const [i,r,c,,t,h] of rows){
    const v=Array(72).fill(0),key=i*64+h;
    v[8*r+c]=v[64+t]=1;
    if(prev.has(key))out.push(prev.get(key).map((x,k)=>x-v[k]));
    prev.set(key,v);
  }
  const full=rank(out,72);
  if(missing)for(let a=2;a<8;a++)for(let b=0;b<2;b++){
    const row=Array(72).fill(0);
    row[64+a]=1;row[64+b]=-1;
    if(rank(out.concat([row]),72)>full)missing.push([a,b]);
  }
  return full-rank(out,64);
}
let checked=0,weights=0,removed=0;
const critical=[];
for(const [side,ranks] of layouts){
  const other=[0,1,2,3,4,5].filter(i=>!side.includes(i));
  for(const cut of [0,1]){
    const rr=[side,other].flatMap(g=>[64,128,256].map(w=>diff(records(g,w,cut))));
    assert.deepEqual(rr,ranks[cut]);checked+=rr.length;
  }
}
for(const [side,w,v] of selected){
  const rows=records(side,w,false);
  assert.equal(rows.length,186);
  rows.forEach(([input,r,c],j)=>{
    const keep=rows.filter((_,k)=>k!==j);
    if(diff(keep)<7){
      const missing=[];
      assert.equal(diff(keep,missing),6);
      critical.push([input+1,w,8*r+c+1,missing]);
    }
    removed++;
  });
  for(let i=0;i<12;i++){
    const sum=Array(264).fill(0);
    assert.equal(v[i].length,rows.length);
    rows.forEach(([input,r,c,,arm,h],j)=>{
      const n=v[i][j];
      sum[8*r+c]+=n;sum[64+64*side.indexOf(input)+h]+=n;sum[256+arm]+=n;
    });
    sum[256+i%2]-=1;sum[258+(i>>1)]+=1;
    assert(sum.every(x=>Math.abs(x)<1e-8));weights++;
  }
}
assert.deepEqual(critical,fragile);
console.log(JSON.stringify([checked,tests.length,weights,removed]));
