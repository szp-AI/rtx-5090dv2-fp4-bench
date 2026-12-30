'use strict';
const A=require('node:assert/strict'),P=require('node:path');
const S=require('./six_study.cjs'),B=require('./six_scale.cjs');
const q=S.read(P.join(__dirname,'six_scale.json.gz'));B.verify(q);
let n=0;
function bad(f){A.throws(f);n++}
for(const m of 'hv'){
 const stem=m+'_012345_64',good='prmt_'+stem;
 for(const [tag,j,x] of [['prmt',0,'0'.repeat(64)],['prmt',11,5],['prmt',14,1],['prmt',15,[[6,383]]],
                         ['prmt',18,20],['prmt',19,[]],['xor',20,'0'.repeat(64)],['mov',13,'0'.repeat(64)]]){
    const changed=structuredClone(q);changed.details[tag+'_'+stem][j]=x;
    bad(()=>B.verify(changed))
 }
 if(process.argv[2]){
   const idx=Object.keys(S.plans()).filter(k=>!k.startsWith('control_')).indexOf(stem);
   const data=S.read(P.join(process.argv[2],'batch-'+String(idx-idx%12).padStart(3,'0')+'.json.gz'))[good];
   A.deepEqual(B.machine(good,data),q.details[good]);
   for(const [a,b] of [['0x7654','0xf654'],['PRMT ','PRMTX '],['0x10000, UPT','0x8000, UPT'],['STG.E ','STL.E ']]){
      const d=structuredClone(data);A(d[2].includes(a));d[2]=d[2].replace(a,b);
      bad(()=>A.deepEqual(B.machine(good,d),q.details[good]))
   }
 }
}
for(const [k,v] of [['gpu_runs',1],['passed',true],['work',q.work*2],['identities',[17,64]],['plan',''],['base','']]){
 const changed=structuredClone(q);changed[k]=v;bad(()=>B.verify(changed))
}
console.log('Rejected',n,'changes.')
