'use strict';
// Independent exact design audit. Center each position-pair block with
// integer weights and check determinants in the five treatment coordinates.
const fs=require('node:fs'),P=require('node:path'),A=require('node:assert/strict'),crypto=require('node:crypto');
const range=n=>Array.from({length:n},(_,i)=>i);
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const alphabet='012345';
const template='012345230451305124421503154032543210';
const plan=['012345','253104','304251','420513','135420','541032'];
const reference=['012345 354102 120534 435021 201453 543210','210345 035412 421053 354201 142530 503124'];
const arms=['q0',0,21,10,2,23];
const abs=x=>x<0n?-x:x;
function gcd(x,y){x=abs(x);y=abs(y);while(y)[x,y]=[y,x%y];return x}
function frac(x,d){
  A(d!==0n);if(d<0n){d=-d;x=-x}
  const g=gcd(x,d);return d===g?String(x/g):String(x/g)+'/'+String(d/g);
}
const max=(p,q)=>p[0]*q[1]>=p[1]*q[0]?p:q;
const number=x=>{const v=Number(x);A(Number.isSafeInteger(v)&&BigInt(v)===x);return v};
function* subsets(n,k,at=0,prefix=[]){
  if(!k){yield prefix;return}
  for(let t=at;t<=n-k;t++)yield*subsets(n,k-1,t+1,prefix.concat(t));
}
const comparisons=[...subsets(6,2)];
function det(matrix){
  const m=matrix.map(r=>r.slice()),n=m.length;
  let div=1n,sign=1n;
  for(let i=0;i<n-1;i++){
    const v=m.findIndex((r,j)=>j>=i&&r[i]!==0n);
    if(v===-1)return 0n;
    if(v!==i){[m[i],m[v]]=[m[v],m[i]];sign=-sign}
    for(let j=i+1;j<n;j++){
      for(let k=i+1;k<n;k++){
        const h=m[i][i]*m[j][k]-m[j][i]*m[i][k];
        A(h%div===0n);m[j][k]=h/div;
      }
    }
    div=m[i][i];
  }
  return sign*m[n-1][n-1];
}
function rows(seq,start,direction,strict){
  const positions=[];
  for(let i=start;i<start+3;i++){
    const origin=36*i+18*direction;
    for(let j=2;j<18;j++)if(!strict||j%6>=2)positions.push(origin+j);
  }
  return positions;
}
function paired(seq,start,direction,strict){
  const sub=rows(seq,start,direction,strict);
  const pairs=[];
  for(const l of sub)for(const r of sub)if(l<r&&Math.floor(l/36)===Math.floor(r/36)&&
     seq[l-1]===seq[r-1]&&seq[l-2]===seq[r-2])pairs.push([l,r]);
  A.equal(pairs.length,strict?9:15);A.equal(new Set(pairs.flat()).size,2*pairs.length);
  return pairs;
}
function center(s,pairs){
  const cols=range(5).map(j=>pairs.map(([l,r])=>BigInt(+(+s[l]===j+1)-+(+s[r]===j+1))));
  const group=pairs.map(([l,r])=>18*(l%18)+r%18);
  const sums=new Map();
  group.forEach((k,i)=>{if(!sums.has(k))sums.set(k,[]);sums.get(k).push(i)});
  const projected=cols.map(col=>col.map((v,i)=>{
    const indices=sums.get(group[i]);
    return 6n*v-6n/BigInt(indices.length)*indices.reduce((u,t)=>u+col[t],0n);
  }));
  const gram=cols.map(row=>projected.map(col=>row.reduce((a,v,k)=>a+v*col[k],0n)));
  return {projected,gram,d:det(gram)};
}
function coefficient(s,pairs){
  const {projected,gram,d}=center(s,pairs);A(d>0n);
  const p=range(5).map(i=>range(pairs.length).map(k=>det(gram.map((row,j)=>row.map((v,q)=>q===i?projected[j][k]:v)))));
  p.unshift(pairs.map(()=>0n));
  let norm=0n,largest=0n;
  const coeff=comparisons.map(([u,v])=>{
    const nums=p[u].map((t,i)=>t-p[v][i]);
    const reduce=nums.reduce(gcd,d);
    const score=2n*nums.reduce((x,n)=>x+n*n,0n);
    if(score>norm)norm=score;
    for(const t of nums)if(abs(t)>largest)largest=abs(t);
    return [number(d/reduce),nums.map(n=>number(n/reduce))];
  });
  return {norm:[norm,d*d],largest:[largest,d],coeff};
}
function experiment(seq,start,direction,strict){
  const pairs=paired(seq,start,direction,strict),limit=strict?1:3;
  const loss=[];let one=[0n,1n],peak=[0n,1n];
  for(let k=0;k<=limit+1;k++){
    const missing=[];let n=0;
    for(const drop of subsets(pairs.length,k)){
      const data=pairs.filter((r,j)=>!drop.includes(j));n++;
      if(center(seq,data).d===0n)missing.push(drop);
      if(k===1){
        const a=coefficient(seq,data);
        one=max(one,a.norm);peak=max(peak,a.largest);
      }
    }
    A.equal(missing.length>0,k>limit);
    loss.push([k,n,missing.length,digest(missing)]);
  }
  const v=coefficient(seq,pairs);
  const bounds=[v.norm,v.largest,one,peak].map(q=>frac(...q));
  return {start,direction,strict,pairs,loss,weights:v.coeff,bounds};
}
function basis(matrix){
  const db=new Map();
  function reduce(v){
    let num=1n,den=1n;
    for(let j=0;j<v.length;j++)if(v[j]!==0n){
      const row=db.get(j);
      if(!row)return [j,v,num,den];
      const scaled=v.map((x,k)=>x*row[j]-row[k]*v[j]);
      const g=scaled.reduce(gcd,0n)||1n;v=scaled.map(x=>x/g);
      num*=row[j];den*=g;const common=gcd(num,den);num/=common;den/=common;
    }
    return [-1,v,num,den];
  }
  for(const v of matrix){const [j,row]=reduce(v);if(j>=0)db.set(j,row)}
  return {reduce,rank:db.size,last:db.has(matrix[0].length-1)};
}
function legacy(table,position,strict){
  const base=[0,1,2,5,4,3].flatMap(v=>[0,1,5,2,4,3].map(j=>(j+v)%6));
  const s=reference[table].split(' ').flatMap(word=>base.map(x=>Number(word[x])));
  const i=rows(s,3,+(position%36>=18),strict);
  const m=i.map(x=>{
    const v=Array(6+18+36+6+1).fill(0n);
    v[Math.floor(x/36)]=1n;v[6+(x%18)]=1n;v[24+6*s[x-2]+s[x-1]]=1n;
    v[60+s[x]]=1n;v[66]=BigInt(+(x===position));return v;
  });
  const complete=basis(m),partial=basis(m.filter((_,k)=>i[k]!==position));
  A(!complete.last);const still_identified=[];
  const changes=comparisons.map(([u,v])=>{
    const contrast=Array(67).fill(0n);contrast[60+u]=1n;contrast[60+v]=-1n;
    if(partial.reduce(contrast)[0]===-1)still_identified.push([u,v]);
    // Eliminating a zero-augmented contrast leaves only the negative
    // fitted change in its last coordinate, scaled by known row factors.
    const [pivot,w,num,den]=complete.reduce(contrast);
    A(pivot<0||pivot===66);
    return frac(-w[66]*den,num);
  });
  return {table:'AB'[table],position,strict,changes,still_identified};
}
function report(){
  const order=plan.map(p=>[...template].map(t=>p[t]).join('')).join('');
  A.equal(order.length,216);
  const perm=s=>A.equal([...s].sort().join(''),alphabet);
  for(let k=0;k<36;k++)perm(range(6).map(i=>order[i*36+k]));
  for(let g=0;g<6;g++){
    const s=order.slice(g*36,(g+1)*36);
    A.equal(s,[...s].reverse().join(''));
    for(let k=0;k<6;k++){perm(s.slice(6*k,6*k+6));perm(range(6).map(r=>s[r*6+k]))}
  }
  const coverage=[[1,6],[2,6],[2,216]].map(([lag,w])=>{
    const bins=range(36).fill(0);let self=0;
    for(let i=0;i<order.length;i++)if(i%w>=lag){
      const u=Number(order[i-lag]),v=Number(order[i]);if(u===v)self++;else bins[u*6+v]++;
    }
    const b=bins.filter((_,i)=>i%7);A(!self);
    return [b.filter(Boolean).length,Math.min(...b),Math.max(...b),self];
  });
  const cases=[];
  for(const start of [0,3])for(const direction of [0,1])for(const strict of [false,true]){
    cases.push(experiment(order,start,direction,strict));
  }
  return {format:'robust-r82-216-1',arms,template,plan,order,reference,comparisons,coverage,cases,
    legacy:[[0,197],[1,130],[1,171]].flatMap(([t,k])=>[false,true].map(b=>legacy(t,k,b))),
    measured:null,throughput:null,decision:null};
}
if(require.main===module){
  const q=report();A.deepEqual(q,JSON.parse(fs.readFileSync(P.join(__dirname,'robust216.json'))));
  console.log('OK 216 placements, 8 independent designs, 6 legacy examples, exact integer coefficients.');
}
module.exports={report,coefficient,paired,center};
