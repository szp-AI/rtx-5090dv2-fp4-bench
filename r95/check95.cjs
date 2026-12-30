'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const sum=x=>x.reduce((a,b)=>a+b,0),rng=n=>Array.from({length:n},(_,i)=>i);
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const norm=x=>Array.isArray(x)?x.map(norm):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,norm(x[k])])):x;
const hash=x=>sha(JSON.stringify(norm(x)));
const eq=assert.deepEqual;
const arms=['a60','a61','a64','a69'];
function owner(k,p,y,x){
  if(k==='xh'||k==='xv'){
    if(p<2)return 4*p+2*(y>>2)+(x>>2);
    return k==='xh'?2*(y>>1)+(x>>2):4*(y>>2)+(x>>1);
  }
  if(k==='a60'||k==='a61'){
    if(p===2)return x<6?2+(y>>2):4+(y>>1);
    const [i,j]=k==='a60'?[x,y]:[y,x];
    return i<3?p:4+2*p+(j>>2);
  }
  if(k==='a64'){
    if(p===2)return (y<6?0:6)+(x>>2);
    if(y>=2&&x<4)return 2+p;
    return (y<4?4:6)+p;
  }
  assert.equal(k,'a69');
  if(p===2)return (y<6?2:6)+(x>>2);
  if(y<3)return p;
  if(x>=5||(x===4&&y===7))return 6+p;
  return 4+p;
}
function layout(k){
  const warps=rng(8).map(()=>[]),all=new Uint8Array(24576);
  for(const p of rng(3))for(const r of rng(8))for(const c of rng(8)){
    const w=owner(k,p,r,c);
    warps[w].push([p,r,c]);
    for(const j of rng(128)){
      const y=j>>3,x=j&7;
      const lane=(y&7)*4+(x>>1),index=(y>>3)*2+(x&1);
      const slot=((w*24+warps[w].length-1)*32+lane)*4+index;
      assert(slot>=0&&slot<all.length&&!all[slot]);all[slot]=1;
    }
  }
  assert(all.every(v=>v===1));
  if(k==='a69')for(const w of [6,7])warps[w].splice(15,0,...warps[w].splice(12,1));
  return warps;
}
function ledger(k){
  const warps=layout(k),per_warp=warps.map(q=>{
    eq(q.length,24);
    const n=f=>new Set(q.map(([p,y,x])=>f(p,y,x))).size;
    const r=n((p,y)=>p*8+y),c=n((p,y,x)=>p*8+x),panels=n(p=>p);
    return [r,c,panels,r+c,4*(r+c)+r+panels,128*(r+c)+r+panels];
  });
  return {per_warp,total:rng(6).map(j=>sum(per_warp.map(row=>row[j]))),
          peak:Math.max(...per_warp.map(r=>r[4])),layout:hash(warps)};
}
function cmp(u,v){
  for(let i=0;i<u.length&&i<v.length;i++){
    const d=Array.isArray(u[i])?cmp(u[i],v[i]):u[i]-v[i];
    if(d)return d;
  }
  return u.length-v.length;
}
function supports(weights,goal,limit){
  const [a,b,d]=weights;
  const profiles=rng(25).map(n=>{
     const shapes=[];
     for(let i=1;i<=Math.min(n,8);i++)for(let j=1;j<=Math.min(n,8);j++)
       if(i*j>=n)shapes.push([a*i+b*j+d,i,j,i*j-n]);
     return shapes.sort(cmp);
  });
  const h=profiles.map(s=>s.length?s[0][0]:0);
  const possible=[];
  for(let z=0;z<=24;z++)for(let x=0;x<=24-z;x++){
    const row=[x,24-x-z,z],cost=sum(row.map(v=>h[v]));
    if(cost<=limit)possible.push([cost,...row]);
  }
  possible.sort(cmp);
  // Marginal dynamic program built bottom up for at most eight parts.
  const dp=[rng(65).map(x=>x?Infinity:0)];
  for(let i=1;i<=8;i++)dp.push(rng(65).map(x=>Math.min(...rng(Math.min(x,24)+1).map(u=>dp[i-1][x-u]+h[u]))));
  const layouts=new Map(),terms=[];
  function branch(start,x,y,z,n,budget){
    if(dp[n][x]+dp[n][y]+dp[n][z]>=budget)return;
    if(!n){
       const parts=[1,2,3].map(j=>terms.map(t=>t[j]).filter(Boolean).sort((a,b)=>b-a)).sort(cmp);
       layouts.set(JSON.stringify(parts),parts);return;
    }
    for(let i=start;i<possible.length;i++){
       const [q,r,s,t]=possible[i];
       if(q*n>=budget)break;
       if(r>x||s>y||t>z)continue;
       terms.push(possible[i]);branch(i,x-r,y-s,z-t,n-1,budget-q);terms.pop();
    }
  }
  branch(0,64,64,64,8,goal);
  const keys=[...layouts.values()].sort(cmp);
  const spans=profiles.map((choices,n)=>choices.filter(x=>x[0]+dp[2][24-n]<=limit));
  function cover(r,c){
     const masks=[];
     for(let m=1;m<2**r.length;m++)if(sum(c.map((v,i)=>v*((m>>i)&1)))>=8)masks.push(m);
     const memo=new Map();
     function place(n,left){
        if(!n)return left.every(t=>t===0);
        const key=[n,...left].join('.');
        if(memo.has(key))return memo.get(key);
        for(let mask of masks){
           const next=left.map((v,j)=>v-((mask>>j)&1));
           if(next.some(v=>v<0||v>=n))continue;
           if(place(n-1,next))return true;
        }
        memo.set(key,false);return false;
     }
     return place(8,r);
  }
  function feasible(s,v){
     const rows=v.map(q=>q[1]),cols=v.map(q=>q[2]);
     for(let i=0;i<v.length;i++)for(let j=0;j<i;j++){
       const common=(r,c)=>{
          const absent=8-sum(r.filter((x,k)=>k!==i&&k!==j));
          return Math.max(0,r[i]+r[j]-8,Math.max(c[i],c[j])<8?absent:0);
       };
       if(common(rows,cols)*common(cols,rows)>v[i][3]+v[j][3])return false;
     }
     for(let k of [1,2]){
        const cap=sum(v.map((x,i)=>x[k]+(x[3-k]===8?s[i]>>3:0)));
        if(cap<16)return false;
     }
     return cover(rows,cols)&&cover(cols,rows);
  }
  function bound(s,maxCost){
     const v=[];
     function go(i,q){
       if(i===s.length){if(feasible(s,v))maxCost=q;return;}
       const rest=sum(s.slice(i+1).map(y=>h[y]));
       for(const part of spans[s[i]]){
          if(part[0]+q+rest>=maxCost)return;
          if(v.some(p=>Math.max(p[1]+part[1]-8,0)*Math.max(p[2]+part[2]-8,0)>p[3]+part[3]))continue;
          v.push(part);go(i+1,q+part[0]);v.pop();
       }
     }
     go(0,0);return maxCost;
  }
  let survivors=0;
  for(let parts of keys){
     const init=parts.map(x=>sum(x.map(t=>h[t])));
     let l=sum(init);
     for(let i=parts.length-1;i>=0&&l<goal;i--){
        const cap=init[i]+goal-l;
        l+=bound(parts[i],cap)-init[i];
     }
     if(l<goal)survivors++;
  }
  return {marginals:keys.length,marginals_sha256:hash(keys),survivors,weights,strictly_below:goal,at_most:limit};
}
function proof(){
  const result=JSON.parse(read('proof95.json'));
  const expected=Object.fromEntries(['xh','xv',...arms].map(k=>[k,ledger(k)]));
  eq(result.layout.arms,expected);
  eq([result.layout.device,result.layout.new_timing,result.layout.ops,result.layout.words],[false,null,3*170*64*65536*32768,24576*170]);
  const passes=[[480,59],[436,60],[430,63],[422,68],[420,255],[92,255]];
  const tests=passes.map(([g,n],i)=>supports(i===5?[1,1,0]:[5,4,1],g,n));
  eq(tests,result.certificate);assert(tests.every(x=>!x.survivors));
  eq(result.optima,arms.map(n=>[expected[n].peak,expected[n].total[4]]));
  eq(result.minimum_vectors,expected.a69.total[3]);eq(result.minimum_distinct_words,expected.a69.total[5]);
  eq(124*92+420,result.minimum_distinct_words);
  console.log('8 warp partitions',tests.map(q=>q.marginals),'joint minima',expected.a69.total);
}
if(require.main===module)proof();
module.exports={layout,owner,proof,ledger,norm,hash,arms};
