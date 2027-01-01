'use strict';
const pg=require('./period_gaps.cjs'),sp=require('./side_pairs.cjs'),fs=require('node:fs'),a=require('node:assert/strict');
let counts=[0,0],total=0;
for(const line of fs.readFileSync(0,'utf8').trim().split(/\r?\n/)){
 const [kind,p,value,without]=JSON.parse(line);
 counts[kind]++;
 if(!kind){
   a.deepEqual(pg.gap(...p),value);total+=3**p[4].length;continue
 }
 const {samples,status,expected}=p;
 for(const v of samples)for(const j of [1,2,3])v[j]=BigInt(v[j]);
 for(const v of status)for(const k of ['mono_ns','utc_ns','finished_ns','share_work'])v[k]=BigInt(v[k]);
 const s=sp.study(samples,status,9,3,40);a.deepEqual(s,expected);
 a.deepEqual(pg.count(samples,status,9,3,s,s.enough,true),value);
 a.deepEqual(pg.count(samples,status,9,3,s,false,false),without);
 a.throws(()=>pg.count(samples,status,9,3,s,true,false));
 if(!s.enough)a.throws(()=>pg.count(samples,status,9,3,s,true,true));
}
a.deepEqual(counts,[120,146]);a.equal(total,49200);
console.log(total,'enumerated possible assignments across',counts[0],'synthetic controls and',counts[1],'counter series');
