'use strict';
// Independent scan by masking all B fields, then finding equal edit lists.
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const bytes=fs.readFileSync(path.join(process.argv[2],'paths82.json.gz'));
ok.equal(require('node:crypto').createHash('sha256').update(bytes).digest('hex'),
         '842ecc2ead1ad127c375099d817ce2134f92fe4a18e047e80df4890dbc0c1f3a');
const d=JSON.parse(require('node:zlib').gunzipSync(bytes));
ok.equal(d.length,1680);
function signature([q,v]){
  return JSON.stringify([q.case,q.registers,q.loop,v.map(z=>z.length===7?z.map((x,j)=>j===2?null:x):z)]);
}
function options(ref){
  const key=signature(d[ref]), edits=new Map();
  d.forEach((row,i)=>{
    if(signature(row)!==key)return;
    const a=[];
    for(let j=row[1].length-1;j>=0;--j){
      const x=d[ref][1][j],y=row[1][j];
      if(x.length===7 && x[2]!==y[2])a.unshift([j,x[2],y[2]]);
    }
    const s=JSON.stringify(a);
    if(a.length && !edits.has(s))edits.set(s,i);
  });
  return edits;
}
const left=options(0),right=options(21);
const common=[...right.keys()].filter(s=>left.has(s));
ok.deepEqual(common.map(s=>[left.get(s),right.get(s)]),[[2,23]]);
const edited=JSON.parse(common[0]);
ok.equal(edited.length,64);
for(const [j,a,b] of edited){
  ok.equal(a+b,36);
  ok.equal(d[0][1][j][6],d[21][1][j][6]);
  ok.deepEqual(d[0][1][j],d[21][1][j]);
  ok.deepEqual(d[2][1][j],d[23][1][j]);
}
const ids=[0,2,10,21,23], stats=ids.map(i=>{
  const ops=d[i][1].filter(v=>v.length===7);
  ok.equal(ops.length,256);
  let hints=0,one=0,four=0;
  for(let k=0;k<256;k++){
    const b=ops[k][2];
    let gap=1;
    while(ops[(k+gap)%256][2]!==b)gap++;
    if(gap===1)one++;
    if(gap===4)four++;
    hints+=(ops[k][6]>>2)&1;
  }
  return [i,hints,one,four];
});
const tags=['q0',...ids], order=[];
for(let i=0;i<6;i++){
  const rows=[];
  for(let z=i;z<i+3;z++){
    const q=[tags[z%6]];
    for(const step of [1,-2,3,-4,5])q.push(tags[(tags.indexOf(q.at(-1))+step+6)%6]);
    rows.push(q);
  }
  rows.push(...rows.slice().reverse().map(x=>x.slice().reverse()));
  const seen=new Set();
  for(const r of rows){
    ok.equal(new Set(r).size,6);
    for(let j=1;j<6;j++)seen.add(JSON.stringify(r.slice(j-1,j+1)));
  }
  ok.equal(seen.size,30);
  order.push(rows);
}
console.log(JSON.stringify([{patterns:[left.size,right.size,common.length],edits:edited,stats},order]));
