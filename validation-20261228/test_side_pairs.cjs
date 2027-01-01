'use strict';
const fs=require("node:fs"),a=require("node:assert/strict"),{study}=require("./side_pairs.cjs");
let n=0;
for(const line of fs.readFileSync(0,'utf8').trim().split(/\r?\n/)){
 let {samples,status,expected}=JSON.parse(line);
 for(const x of samples) for(const k of [1,2,3]) x[k]=BigInt(x[k]);
 for(const x of status) for(const k of ['mono_ns','utc_ns','finished_ns','share_work']) x[k]=BigInt(x[k]);
 a.deepEqual(study(samples,status,9,3,40),expected);n++;
}
a.equal(n,146);
const m=[0,0n,0n,1n,0,0,0,0];
for (const x of [[m,m],[[0,0n,-1n,0n,0,0,0,0]],[[0,0n,0n,-1n,0,0,0,0]],[[0,0n,0n,1n,0,0,-1,0]],[[0,0n,0n,1n,0,0,0,1e11]]]) {
 a.throws(()=>study(x,[],9,3,40))
}
console.log('Two calculations agree on all',n,'synthetic controls and reject 5 malformed series.');
