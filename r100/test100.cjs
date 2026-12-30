'use strict';
const {runs,scope}=require('./check100.cjs'),fs=require('node:fs'),ok=require('node:assert/strict');
const data=JSON.parse(fs.readFileSync(0));
ok.equal(data.length,3125);
for(let [gap,answer] of data)ok.deepStrictEqual(runs(gap),answer);
function fake(a,b){return {exits:[a,b],starts:[a,b],global_exits:[a,b],cycles:[4,8]}}
let control=scope(fake([4,6,7],[5,8,10]),[fake([1,1],[3,5]),fake([0,4,4],[2,6,6])]);
ok.deepStrictEqual(control.exits.bounds,[[4,3],[6,6]]);ok.deepStrictEqual(control.exits.positive,[[1,1,1,1,0]]);
console.log('R100 boundary tests',data.length);
