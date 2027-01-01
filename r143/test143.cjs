'use strict'
const ok=require('node:assert/strict'),fs=require('node:fs')
const {checkPlan,check,passes}=require('./check143.cjs')
checkPlan()
const cases=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(JSON.parse)
ok.deepEqual(cases.pop(),['checked',30,971])
ok.equal(cases.length,30)
const cap=4n*70093866270720n*10n
ok(!passes([cap,23117824n],[cap,1n]))
ok(passes([cap-1n,23117824n],[cap,1n]))
ok(!passes([100000000n,1n],[102244000n,1n]))
ok(passes([100000000n,1n],[102244001n,1n]))
let n=0,passed=0
for(const [kind,rows,bits,usable,expected] of cases){
 ok.equal(kind,'synthetic timing')
 const recalc=()=>check(rows,bits,usable)
 const out=recalc()
 ok.deepEqual(out,expected)
 if(out.eligible)passed++
 if(!n){
   function change(x,j,v){
    const a=x[j]
    try{x[j]=v;ok.throws(recalc);n++}finally{x[j]=a}
   }
   for(const row of rows)change(row,1,-1)
   for(let i=0;i<bits.length;i++)change(bits,i,!bits[i])
   for(const i of [0,9,10,29,30,129,130,321,322,609]){
    for(const [j,val] of [[0,'bad'],[3,false],[3,1],[4,0],[5,-1],[5,1.5],[5,1200000000]])change(rows[i],j,val)
   }
   ok.throws(()=>check(rows.slice(1),bits,true))
   ok.throws(()=>check(rows,bits.slice(1),true))
   ok.throws(()=>check(rows,bits,1))
   n+=3
   ok.deepEqual(recalc(),out)
 }
}
ok.equal(n,971);ok.equal(passed,10)
console.log('Matched 30 synthetic selections and rejected',n,'variants. No measurement')
