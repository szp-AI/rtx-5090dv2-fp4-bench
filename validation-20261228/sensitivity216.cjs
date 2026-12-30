'use strict';
// Check a local sensitivity216.py output using independent centered fits.
// Pass two paths (input, result), or use --fixtures with JSON on stdin.
const fs=require('node:fs'),a=require('node:assert/strict'),P=require('node:path');
const {paired,center,coefficient}=require('./robust216.cjs');
const reference=JSON.parse(fs.readFileSync(P.join(__dirname,'robust216.json')));
function gcd(x,y){return y===0n?(x<0n?-x:x):gcd(y,x%y)}
function reduce(n,d){a(d>0n);const g=gcd(n,d);return [n/g,d/g]}
function fmt(z){const [n,d]=reduce(...z);return d===1n?String(n):String(n)+'/'+String(d)}
const absolute=x=>x<0n?-x:x;
const diff=(u,v)=>reduce(u[0]*v[1]-u[1]*v[0],u[1]*v[1]);
const compare=(u,v)=>u[0]*v[1]<u[1]*v[0];
const low=t=>t.reduce((x,y)=>compare(x,y)?x:y);
const high=t=>t.reduce((x,y)=>compare(y,x)?x:y);
function fit(s,pairs,times){
  if(center(s,pairs).d===0n)return null;
  const equations=pairs.map(([k,l])=>BigInt(times[k])-BigInt(times[l]));
  const c=coefficient(s,pairs).coeff;
  const effects=c.map(([d,v])=>reduce(v.reduce((z,n,i)=>z+BigInt(n)*equations[i],0n),BigInt(d)));
  const gain=c.map(([d,v])=>reduce(2n*v.reduce((z,n)=>z+absolute(BigInt(n)),0n),BigInt(d)));
  const params=[[0n,1n],...effects.slice(0,5).map(([u,v])=>[-u,v])];
  const remainders=pairs.map(([k,l],i)=>diff([equations[i],1n],diff(params[s[k]],params[s[l]])));
  const residual=high(pairs.map(([k,l],i)=>{
    const cluster=pairs.flatMap(([u,v],j)=>k%18===u%18&&l%18===v%18?[remainders[j]]:[]);
    let z=[0n,1n];
    for(const r of cluster)z=diff(z,diff(r,remainders[i]));
    return reduce(absolute(z[0]),z[1]*BigInt(cluster.length));
  }));
  return {effects,gain,residual};
}
function recompute(doc,result){
  a.equal(doc.format,'r82-response-216-1');a.equal(doc.records.length,216);
  const {order:s,arms,comparisons}=reference;
  const times=doc.records.map(([i,j,k,ran,v],t)=>{
    a.deepEqual([i,j,k,ran],[Math.floor(t/36),t%36,arms[s[t]],true]);
    a(v===null||(Number.isSafeInteger(v)&&v>0));return v;
  });
  const bound=result.error_assumption_ns;
  a(bound===null||(Number.isSafeInteger(bound)&&bound>=0));
  const cases=[];
  for(const start of [0,3])for(const direction of [0,1])for(const strict of [false,true]){
    const all=paired(s,start,direction,strict);
    const missing=times.flatMap((n,k)=>n===null&&Math.floor(k/108)===start/3&&Math.floor(k/18)%2===direction?[k]:[]);
    const use=all.filter(p=>!p.some(i=>missing.includes(i)));
    const first=fit(s,use,times);
    const row={start,direction,strict,missing,paired_count:use.length,lost_pairs:all.length-use.length,identified:!!first,estimates:null};
    cases.push(row);if(!first)continue;
    row.largest_absolute_residual_ns=fmt(first.residual);
    row.singular_if_also_dropped=[];row.perfect_after_exclusion=[];
    const fits=[first];
    for(let t=0;t<use.length;t++){
      const f=fit(s,use.filter((_,j)=>t!==j),times);
      if(!f){row.singular_if_also_dropped.push(use[t]);continue}
      if(first.residual[0]&&!f.residual[0])row.perfect_after_exclusion.push(use[t]);
      fits.push(f);
    }
    row.estimates=comparisons.map((_,i)=>{
      const out={fitted_ns:fmt(first.effects[i]),leave_one_ns:null,conditional_ns:null};
      if(row.singular_if_also_dropped.length)return out;
      const v=fits.map(f=>f.effects[i]);
      out.leave_one_ns=[fmt(low(v)),fmt(high(v))];
      if(bound!==null){
        const extreme=sign=>fits.map(f=>diff(f.effects[i],[sign*BigInt(bound)*f.gain[i][0],f.gain[i][1]]));
        out.conditional_ns=[fmt(low(extreme(1n))),fmt(high(extreme(-1n)))];
      }
      return out;
    });
  }
  a.deepEqual(result,{format:'r82-sensitivity-216-1',error_assumption_ns:bound,comparisons:comparisons.map(p=>p.map(i=>arms[i])),
          cases,throughput:null,decision:null});
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const tests=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [data,result] of tests)recompute(data,result);
    console.log('Independent sensitivity checks',tests.length);
  }else{
    a.equal(process.argv.length,4);
    recompute(...process.argv.slice(2).map(t=>JSON.parse(fs.readFileSync(t,'utf8'))));
    console.log('Verified R82 launch order, every available pair, influence and conditional limits.');
  }
}
module.exports={recompute};
