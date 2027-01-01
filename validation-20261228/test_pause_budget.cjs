'use strict';
const fs=require('node:fs'),a=require('node:assert/strict'),{allot,limits}=require('./pause_budget.cjs');
const [cases,probes]=JSON.parse(fs.readFileSync(0));
a.equal(cases.length,4412);a.equal(probes.length,1200);
for(const [s,b,r,test]of cases)a.deepEqual(allot(s,b,r),test);
for(const [jobs,ok,e,s,test]of probes)a.deepEqual(limits(jobs,ok,e,s),test);
for(const f of [()=>allot(0,[],[]),()=>allot(5,[[4,3]],[]),()=>allot(5,[],[[0,1,-1]]),
   ()=>limits([2,1],[],0),()=>limits([],[[1,-3]],0)])a.throws(f);
console.log('Reverse schedule and censoring match',cases.length,probes.length,'and 5 guards');
