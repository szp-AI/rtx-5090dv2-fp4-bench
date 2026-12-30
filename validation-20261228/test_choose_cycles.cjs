'use strict';
const a=require('node:assert/strict'),{data,verify}=require('./choose_cycles.cjs');
verify(data);
let n=0;
for(const [key,z]of Object.entries(data.study.rank)){
 for(let i=0;i<z.groups;i++){
   for(const part of ['rank','holdout']){
     const v=structuredClone(data),field=part==='rank'?'choice':'choices';
     v.study[part][key][field][i]^=1;
     a.throws(()=>verify(v));n++
   }
 }
}
for(const k of Object.keys(data.matrix)){
 for(const i of data.inputs.keys())for(let j=0;j<4;j++){
   const z=structuredClone(data);
   z.matrix[k][i][j][0]=z.matrix[k][i][j][1]+1;
   a.throws(()=>verify(z));n++
 }
}
a.equal(n,372);console.log('Corrupt choices and counters refused',n)
