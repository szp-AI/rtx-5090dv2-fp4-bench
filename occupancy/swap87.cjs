'use strict';
// Independently construct rings and search for opposite integer weights.
const fs=require('node:fs'), ok=require('node:assert/strict');
const raw=fs.readFileSync(process.argv[2]);
ok.equal(require('node:crypto').createHash('sha256').update(raw).digest('hex'),
  '24f16b7d82889264902ee5c8d4c4d9527e6c9a32f5cee1185e8fe3137fb02df5');
const proof=JSON.parse(raw), W=[Array(48).fill(0), ...proof.inverse.slice(-7)];
const replies=JSON.parse(fs.readFileSync(0));
const range=n=>Array.from({length:n},(_,i)=>i);
const inputs=range(6);
const sizes=[64,128,256];
let checked=0, masks=0, recovered=0;
function ring(i,h,variant){
  if(!variant)return range(8).map(j=>(i+3*h+[1,3,5,7][(i+h)%4]*j)&7);
  const templates=[[0,1,2,4,3,6,7,5],[7,2,3,1,4,5,6,0],[2,3,0,6,1,4,5,7]];
  return templates[h].map(k=>k^i);
}
function coverage(rows){
  const hist=new Set(),pairs=new Set();
  for(const q of rows)for(let j=1;j<64;j++){
    if(j%8>0)pairs.add(8*q[j-1]+q[j]);
    if(j%8>=2)hist.add(8*q[j-2]+q[j-1]);
  }
  return [hist.size,pairs.size];
}
for(const [variant,report] of replies.entries()){
  const plain=[], count={};
  for(const [i,order] of ['012','021','102','120','201','210'].entries()){
    for(const digit of order){
      const h=Number(digit), r=ring(i,h,variant);
      const q=range(64).map(j=>r[((j>>3)+proof.layout[j%8])&7]);
      ok.equal(q.filter((t,j)=>j>1 && t===q[j-2]).length,7);
      plain.push([i+3,sizes[h],q]);
      checked+=q.length;
    }
  }
  ok.deepEqual(plain,report.plain);
  const tags=plain.map(g=>g[2]);
  ok.deepEqual(coverage(tags),report.pooled);
  const sequence=[2,3,...tags.flat(),0,1];
  const edges=[0,0];
  for(let j=2;j<sequence.length;j+=64){
    for(let lag=1;lag<=2;lag++)for(let d=0;d<lag;d++)
      edges[lag-1]+=+(sequence[j+d]===sequence[j+d-lag]);
  }
  ok.deepEqual(edges,report.edges);
  for(const [h,width] of sizes.entries()){
    const groups=plain.filter(g=>g[1]===width).map(g=>g[2]);
    ok.deepEqual(coverage(groups),report.by_width[h]);
    for(let a=2;a<8;a++){
      const swaps=[];
      for(let b=0;b<2;b++){
        const weight=inputs.map(i=>{
          const r=ring(i,h,variant), ref=W[r.indexOf(b)], arm=W[r.indexOf(a)];
          return ref.map((q,k)=>q-arm[k]);
        });
        const pairs=[];
        for(let i=0;i<6;i++)for(let j=i+1;j<6;j++){
          if(!weight[i].every((v,k)=>v===-weight[j][k]))continue;
          pairs.push([i,j]);
          if(!variant)continue;
          const signal=(k)=>groups[k].flatMap((t,s,q)=>s%8<2 ? [] : [
            30600000+(s*123457+5000*h)%900001-450000+
            (k+1)*(8*q[s-2]+q[s-1])*2000-(t===a?900000:0)
          ]);
          const left=signal(i),right=signal(j);
          const total=weight[i].reduce((sum,v,k)=>sum+BigInt(v)*BigInt(left[k]-right[k]),0n);
          ok.equal(total,1800000n*BigInt(proof.scale)); recovered++;
        }
        swaps.push(pairs);
      }
      ok.deepEqual([width,a,swaps],report.pairs[h*6+a-2]);
      for(const omit of inputs){
        const code=swaps.map(g=>g.filter(pair=>!pair.includes(omit)).length).join('');
        count[code]=(count[code]||0)+1; masks+=2;
      }
    }
  }
  ok.deepEqual(count,report.subsets);
}
console.log(JSON.stringify([checked,masks,recovered]));
