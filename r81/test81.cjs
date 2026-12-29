'use strict';
const fs=require('node:fs'),a=require('node:assert/strict'),{verify,step}=require('./proof81.cjs');
let docs=JSON.parse(fs.readFileSync(0));
a.equal(docs.length,113);
let count=0;
for(const [rows,l,r,res] of docs){
 verify(rows,l,r,res);
 for(let mutate of [q=>{q.minimum.outside_ps++},q=>{q.maximum.outside_ps--},
      q=>{q.first.sha='x'},q=>{q.last.interior++},q=>{q.minimum.sha='bad'},
      q=>{q.path.push([-1,rows.length,0])},q=>{q.path.push([1,0,5])}]){
    const v=structuredClone(res);mutate(v);a.throws(()=>verify(rows,l,r,v),a.AssertionError);count++;
 }
 if(res.path.length){
    for(const m of [v=>{v.path[0][2]++},v=>{v.path.pop()},v=>{v.path.push(v.path[0])}]){
       const v=structuredClone(res);m(v);a.throws(()=>verify(rows,l,r,v),a.AssertionError);count++;
    }
 }
}
a.throws(()=>step([0,0,0,0,0,0],[1,0,3,0,1,0],[1,0,3,0,1,4]),a.AssertionError);
console.log('Numerical controls',docs.length,'rejected changes',count+1);
