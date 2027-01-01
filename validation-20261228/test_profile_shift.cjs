'use strict';
const a=require('node:assert/strict'),fs=require('node:fs');
const {compare,summary,cohort}=require('./profile_shift.cjs');
const [data,changes,cohorts]=JSON.parse(fs.readFileSync(0));
a.equal(changes.length,4900);a.equal(cohorts.length,70);
const sample=data.map(([version,limit,watts,t,b,core,core_offset,mem,mem_offset,mV])=>
 ({version,limit,watts,speed:t/10,marked_verified:!!b,core,core_offset,mem,mem_offset,mV}));
const use=indices=>indices.map(j=>sample[j]).reverse();
for(const [x,y,v]of changes)a.deepEqual(compare(use(x),use(y)),v);
for(const [ids,rows,expected]of cohorts){
 a.deepEqual(cohort(use(ids)),rows);
 a.deepEqual(summary(use(ids)),expected)
}
for(const k of ['limit','core','core_offset','mem','mem_offset','mV']){
 const values=sample.slice(0,3).map(v=>({...v}));values[1][k]+=1;
 a.deepEqual(cohort(values),[])
}
console.log('Reversed inputs and 6 field changes checked',changes.length,cohorts.length);
