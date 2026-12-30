'use strict';
const s=require('./six_study.cjs'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
function frequency(ns){
 return [...new Set(ns)].sort((a,b)=>a-b).map(k=>[k,ns.filter(t=>t===k).length])
}
function test(q,original,dir){
 a.equal(q.format,'six-optimization-1');a.equal(q.actual_runs,0);a.equal(q.selection,null);a.equal(q.accepted,null);
 const plans=s.plans(),names=Object.keys(plans).filter(k=>!k.startsWith('control_'));
 a.equal(names.length,540);a.deepEqual(names.slice().sort(),Object.keys(q.details).sort());
 if(dir)for(let i=0;i<names.length;i+=12){
    const data=s.read(path.join(dir,'batch-'+String(i).padStart(3,'0')+'.json.gz'));
    a.deepEqual(names.slice(i,i+12).sort(),Object.keys(data).sort());
    for(const k of Object.keys(data))a.deepEqual(s.audit(k,data[k],plans[k]),q.details[k],k);
 }
 const result=[];
 for(const layout of 'hv')for(const unroll of [16,32,64]){
   const use=names.filter(k=>plans[k].m===layout&&plans[k].u===unroll),rows=use.map(k=>q.details[k]);
   const uniq=i=>new Set(rows.map(r=>r[i])).size;
   a.equal(use.length,90);
   for(const k of use){
     const b=original.details[k],p=q.details[k];
     a.deepEqual(b.slice(0,2),p.slice(0,2));a.notEqual(p[2],b[2]);a.notEqual(p[3],b[3]);
     a.deepEqual(p.slice(5,8),[0,0,0]);a.equal(p[9],6*unroll);a.equal(p[12],6);a.equal(p[14],p[11]-3);
     const d=p[15].flatMap(([gap,n])=>Array(n).fill(gap));
     a.equal(d.length,unroll*6);a.equal(d.reduce((x,y)=>x+y,0),unroll*36);
   }
   result.push({layout,unroll,unique:[0,1,2,3].map(uniq),loops:uniq(13),fit:rows.filter(x=>x[4]<=64).length,
     registers:frequency(rows.map(x=>x[4])),minimum:frequency(rows.map(x=>Math.min(...x[15].map(y=>y[0])))),
     balanced:rows.filter(x=>x[15].every(([k])=>k===6)).length,
     moves:frequency(rows.map(x=>x[14])),pads:frequency(rows.map(x=>x[10])),
     extras:frequency(use.map(k=>q.details[k][10]+q.details[k][11]-original.details[k][11]-original.details[k][10]))});
 }
 a.deepEqual(result,q.summary)
}
if(require.main===module){
 const p=path.join(__dirname,'six_study.json.gz'),original=s.read(p),q=s.read(path.join(__dirname,'six_compare.json.gz'));
 a.equal(q.same,require('node:crypto').createHash('sha256').update(z.gunzipSync(fs.readFileSync(p))).digest('hex'));
 test(q,original,process.argv[2]);console.log('Checked all PTX pairs'+(process.argv[2]?' and second cache.':'.'))
}
module.exports={test,frequency};
