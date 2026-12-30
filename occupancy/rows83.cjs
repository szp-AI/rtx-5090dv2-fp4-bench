'use strict';
// Independent small normal equations after demeaning positions and histories.
const ok = require('node:assert/strict');
const [table, selected, tests] = JSON.parse(require('node:fs').readFileSync(0));
const sides = [[0,1,3], [2,4,5]];
const range = n => Array.from({length:n}, (_,i) => i);
const vec = fn => range(7).map(fn);  // omit q0
const dot = (a,b) => a.reduce((s,x,i) => s+x*b[i], 0);
const pairs = range(12).map(j => vec(k => +(k+1 === j%2) - +(k+1 === 2+(j>>1))));
const near = (a,b) => ok(Number.isFinite(a) && Math.abs(a-b)<1e-8);
function* orders(p,rest){
  if(!rest.length) yield [...p,7];
  for(const x of rest) yield* orders([...p,x], rest.filter(y => y!==x));
}
const permitted = new Set();
for(const p of orders([0],[1,2,3,4,5,6])){
  if(p.slice(1).every((n,i) => [1,2,6,7].includes((8+n-p[i])%8))) permitted.add(p.join(''));
}
function inverse(m){
  const a = m.map((row,i) => [...row,...vec(j => +(i===j))]);
  for(let i=0;i<7;i++){
    ok(a[i][i]>1e-8);
    const d = a[i][i];
    a[i]=a[i].map(x=>x/d);
    for(let j=0;j<7;j++){
      if(i===j) continue;
      const t=a[j][i];
      a[j]=a[j].map((x,k)=>x-t*a[i][k]);
    }
  }
  return a.map(r=>r.slice(7));
}
function reduced(p, side, width){
  const h = [64,128,256].indexOf(width);
  const tags = p.flatMap(t => [0,1,7,2,6,3,5,4].map(z=>(t+z)%8));
  const bucket = new Map();
  for(let j=2;j<64;j++){
    const key = 8*tags[j-2]+tags[j-1];
    if(!bucket.has(key)) bucket.set(key,[]);
    bucket.get(key).push(j);
  }
  // At fixed input the affine program map is bijective. Equal-prefix
  // classes therefore partition the positions identically across inputs.
  const z = [], diag = [];
  for(const input of side) for(let j=2;j<64;j++){
    const group = bucket.get(8*tags[j-2]+tags[j-1]);
    const arm = (i,r) => (i+3*h+[1,3,5,7][(i+h)%4]*tags[r])%8;
    const u = vec(()=>0);
    for(const i of side) for(const r of group){
      const a = arm(i,r);
      if(a) u[a-1] += (+(i===input)-1/3)*(+(r===j)-1/group.length);
    }
    z.push(u);
    diag.push((2/3)*(1-1/group.length));
  }
  const inv = inverse(vec(i=>vec(j=>z.reduce((s,v)=>s+v[i]*v[j],0))));
  let lost=0;
  // Freeing one response removes zz' / diag from the information
  // matrix. Singleton histories were already projected out.
  for(let j=0;j<z.length;j++){
    if(diag[j]===0) continue;
    const f = 1-dot(z[j], inv.map(row=>dot(row,z[j])))/diag[j];
    if(Math.abs(f)<1e-9) lost++;
    else ok(f>1e-6);
  }
  const weights = pairs.map(c=>{
    const coef = inv.map(row=>dot(c,row));
    return z.map(v=>dot(v,coef));
  });
  return {weights,lost};
}
let cells=0, trials=0, vectors=0;
for(const [p,norm,peak,loss] of table){
  ok(permitted.delete(p.join('')));
  let worst=0, largest=0, fragile=0;
  for(const side of sides) for(const width of [64,128,256]){
    const {weights,lost}=reduced(p,side,width);
    cells++; trials+=weights[0].length; fragile+=lost;
    worst=Math.max(worst,...weights.map(v=>Math.hypot(...v)));
    largest=Math.max(largest,...weights.flat().map(Math.abs));
    if(p.join('')==='02135467'){
      const [,,other]=selected.find(([s,w])=>s.join()===side.join() && w===width);
      weights.forEach((v,i)=>{
        ok.equal(other[i].length,v.length);
        v.forEach((x,k)=>near(x,other[i][k]));
        vectors++;
      });
    }
  }
  near(worst,norm); near(largest,peak); ok.equal(fragile,loss);
}
ok.equal(permitted.size,0);
ok.equal(table.filter(r=>r[3]===0).length,10);
ok(table[1][1] - table[0][1] > 0.11);
// Reconstruct actual group prefixes and screening axes for the adverse case.
const counts=Array(64).fill(0), data=[], prior=[2,3];
let changed=0;
['012','021','102','120','201','210'].forEach((word,i)=>{
  [...word].map(Number).forEach((h,rank)=>{
    const step=[1,3,5,7][(i+h)%4];
    table[0][0].forEach((row,r)=>{
      let t=(i+3*h+step*row)%8;
      [0,1,-2,3,-4,5,-6,7].forEach((inc,c)=>{
        t=(t+step*inc+64)%8;
        if(row!==r) changed++;
        const hist=prior.at(-2)*8+prior.at(-1);
        if(!h){
          counts[hist]+=[4,6,-10,0,0,0,0,0][t];
          data.push([i,r,c,rank,t,hist]);
        }
        prior.push(t);
      });
    });
  });
});
ok.equal(changed,576);
ok.equal(data.length,384);
for(const [base,ref,x,y,wins,omit] of tests){
  const total=(arm,k,j)=>data.reduce((s,r)=>
    s+((r[4]===arm && (k===undefined || r[k]!==j)) ? base+1400*Math.sign(counts[r[5]]) : 0),0);
  ok.equal(total(2),x);ok.equal(total(ref),y);
  ok.equal(range(6).filter(i=>x-total(2,0,i)<y-total(ref,0,i)).length,wins);
  near(omit,Math.min(...[6,8,8,3].flatMap((n,k)=>range(n).map(j=>total(ref,k,j)/total(2,k,j)))));
  ok(omit>1 && wins>=5 && y*100000>=x*102244 && 70093866270720n*48n>=23117824n*BigInt(x)*100n);
}
console.log(JSON.stringify([table.length,cells,trials,vectors,tests.length]));
