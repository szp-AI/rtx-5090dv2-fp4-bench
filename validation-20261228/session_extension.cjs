'use strict';
// Recompute the complete distribution, then remove the earlier bins by value.
// Private input data and raw timestamps are not written.
const path=require('node:path'),fs=require('node:fs'),zlib=require('node:zlib'),assert=require('node:assert/strict'),H=require('node:crypto');
const {build}=require('./window_counts.cjs');
const get=name=>fs.readFileSync(path.join(__dirname,name+'.json')),prior=JSON.parse(get('window_counts'));
const sum=a=>a.reduce((x,y)=>x+y,0);
const list=row=>new Map(row[1].map((v,i)=>[row[0]+i,v]));
const parse=f=>JSON.parse(zlib.gunzipSync(fs.readFileSync(f)));
const tags=['confirmed','accepted','all_replies'];
function validate(doc) {
  assert.equal(doc.schema,'rolling-extension-1');
  assert.equal(doc.prior,H.createHash('sha256').update(get('window_counts')).digest('hex'));
  assert.deepEqual(doc.columns,['seconds','accepted','confirmed','stale','invalid']);
  assert.equal(doc.energy,null);assert.equal(doc.settlement,null);
  const {earlier:x,recent:y,added:a,dropped:b}=doc;
  for(const row of [a,b,x,y])assert(row.length===5&&row.every(v=>Number.isSafeInteger(v)&&v>=0)&&row[1]>=row[2]);
  assert(a[0]===b[0]&&a[0]>0&&a[0]<86400&&x[0]===y[0]&&x[0]===86400);
  assert(a.every((v,i)=>v-b[i]===y[i]-x[i]));
  let earlier=null;
  const total={};
  for(const [j,k] of tags.entries()){
    const row=doc.groups[k],current=[y[2],y[1],y[1]+y[3]+y[4]][j];
    const d=list(row);
    assert(row[1].every(n=>Number.isSafeInteger(n)&&n>=0)&&row[1][0]>0&&row[1].at(-1)>0);
    assert(d.get(current)>0&&sum(row[1])===a[0]);
    const seq=[...d.entries()].flatMap(([l,n])=>Array(n).fill(l));
    if(earlier)assert(seq.every((x,i)=>x>=earlier[i]));
    earlier=seq;
    const both=list(prior.groups[k]);for(const [v,t] of d)both.set(v,(both.get(v)||0)+t);
    total[k]=both;
  }
  return total;
}
function recover(doc,original,closed){
  const summary=validate(doc);const old=original.parts,tail=closed.tail;
  const parts=old.slice(0,-1).concat(tail);
  const a=old.at(-1).reports.at(-1)[0],b=tail.reports.at(-1)[0];
  assert.equal(b-a,doc.added[0]);
  for(const field of ['reports','outcomes','jobs'])assert.deepEqual(tail[field].slice(0,old.at(-1)[field].length),old.at(-1)[field]);
  const day=get('production_days');
  assert.deepEqual(build(old,day),prior);
  const next=build(parts,day);
  for(const key of tags)assert.deepEqual(summary[key],list(next.groups[key]));
  function counts(l,h){
    const row=[h-l,0,0,0,0];
    for(const p of parts){
      let n=0;
      for(const [t,k]of p.outcomes){
         if(k==='ok')n++;
         if(l>=t||t>h)continue;
         if(k==='ok'){row[1]++;row[2]+=Number(n<=p.reports.at(-1)[2])}
         else if(k==='stale')row[3]++;else if(k==='invalid')row[4]++
      }
    }
    return row;
  }
  for(const [k,l,h]of [['earlier',a-86400,a],['recent',b-86400,b],['added',a,b],['dropped',a-86400,b-86400]]){
    assert.deepEqual(doc[k],counts(l,h))
  }
}
if(require.main===module){
  const d=JSON.parse(get('session_extension')),x=validate(d);
  if(process.argv[2])recover(d,parse(process.argv[2]),parse(process.argv[3]));
  for(const row of ['earlier','recent','added','dropped'])for(let j=0;j<5;j++){
    const v=structuredClone(d);v[row][j]++;assert.throws(()=>validate(v))
  }
  console.log('Later-day distribution',sum([...x.confirmed.values()]),Math.max(...x.confirmed.keys()))
}
module.exports={recover,validate};

