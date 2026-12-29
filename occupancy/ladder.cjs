'use strict';
// Independent block packing and four-symbol recurrence. No device access.
const assert=require('node:assert/strict');
const plan=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
assert.equal(plan.offline,true);
assert.equal(plan.qualification,null);
assert.equal(plan.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
function fit(bytes,limit) {
  let n=0;
  while(n<6 && (n+1)*(bytes+1024)<=limit) n++;
  return n;
}
const ladder=[];
for(let bytes=0;bytes<=49152;bytes++) {
  const n=fit(bytes,102400);
  if(n*(bytes+1024)!==92160) continue;
  ladder.push([bytes,n,n*8,Math.ceil(1020/(n*170)),fit(bytes,131072)]);
}
assert.deepEqual(ladder,plan.ladder);
assert.deepEqual(ladder.map(r=>r[1]),[6,5,4,3,2]);
const sizes=ladder.filter(r=>r[3]===2).map(r=>r[0]);
assert.deepEqual(sizes,[17408,22016,29696]);
const rows=plan.schedule;
assert.equal(rows.length,978);
for(let j=0;j<3;j++){
  assert.deepEqual(rows[j],['layout',0,-1,sizes[j]]);
  assert.deepEqual(rows[5-j],['warm',1,-1,sizes[j]]);
}
const rules=[
 [[2,1,1,1],[1,1,1,0],[1,1,1,2],[2,1,1,0],[2,1,1,2],[1,1,1,1]],
 [[1,2,2,0],[1,2,2,1],[2,1,1,1],[1,2,2,2],[2,1,1,2],[2,1,1,0]]
];
const strata=[[3,0],[3,1],[4,1],[4,0]];
const scored=[];
for(const [g,[input,side]] of strata.entries()){
  const counts=new Uint16Array(81);
  const pair=new Uint16Array(36*9);
  const triple=new Uint16Array(6*3*27);
  const powers=Array.from({length:4},()=>[0,0,0]);
  const costs=[0,0,0,0];
  const labels=[];
  for(let i=0;i<27;i++){
    const t=side?26-i:i, a=Math.floor(t/9),b=Math.floor(t/3)%3,c=t%3;
    const arm=(side?[2*a+2*b+2,2*a+2*b+2*c,2*a+b]:[2*b,2*a+2*b,a+b+c+2]).map(x=>x%3);
    for(const [x,y,z,k] of rules[side])
      arm.push((x*arm.at(-3)+y*arm.at(-2)+z*arm.at(-1)+k)%3);
    let cell=0;
    for(let j=0;j<9;j++){
      const pos=9*i+j, m=arm[j];
      assert.deepEqual(rows[6+g*243+pos],[j<3?'prime':'score',input,side,sizes[m]]);
      for(let k=0;k<j;k++) pair[9*(cell++)+3*arm[k]+m]++;
      if(j<3) continue;
      labels.push(m);
      const [u,v,w]=arm.slice(j-3,j);
      counts[27*u+9*v+3*w+m]++;
      for(const [p,ab] of [3*u+v,3*u+w,3*v+w].entries())
        triple[((j-3)*3+p)*27+ab*3+m]++;
      for(let k=0;k<4;k++) powers[k][m]+=pos**k;
      const coeff=[5,-8,3][m];
      costs[0]+=coeff*(pos*(2*pos+13)+7*sizes[m]+6*sizes[u]+5*sizes[v]+4*sizes[w]);
      if(u===0 && v===1 && w===2) costs[1]+=coeff;
      if(m===1) costs[2]+=coeff;
      if(j===3 && u+v+w===0) costs[3]+=coeff;
    }
  }
  assert(pair.every(n=>n===3) && triple.every(n=>n===1) && counts.every(n=>n===2));
  assert.deepEqual(costs,plan.synthetic_contrasts[side]);
  assert.deepEqual(powers,plan.moments[side]);
  for(const p of powers.slice(0,3))assert.equal(new Set(p).size,1);
  scored.push(labels);
}
for(const i of [0,2])assert.deepEqual(scored[i],scored[i+1].slice().reverse());
for(const input of [3,4]){
  const sums=[0n,0n,0n];
  for(const [i,[phase,k,,n]] of rows.entries())
    if(k===input && phase==='score') sums[sizes.indexOf(n)]+=BigInt(i)**3n;
  assert.equal(new Set(sums).size,1);
}
console.log('Offline only. Matched all 49153 byte choices and 978 planned calls, 648 scored.');
// Optional synthetic query and launch trace from the R61 host simulation.
if(plan.mock){
  const queries=[[0,6],...ladder.map(([size,cap])=>[size,cap])];
  const check=(q,c)=>assert.deepEqual([q,c],[queries,rows]);
  check(plan.mock.queries,plan.mock.calls);
  for(const value of [21504,22528]){
    assert.equal(fit(value,102400),4);
    const change=x=>x===22016?value:x;
    assert.throws(()=>check(queries.map(([x,y])=>[change(x),y]),rows),assert.AssertionError);
    assert.throws(()=>check(queries,rows.map(([p,i,s,x])=>[p,i,s,change(x)])),assert.AssertionError);
  }
  console.log('Mock byte trace matched; four same-capacity substitutions rejected.');
}
