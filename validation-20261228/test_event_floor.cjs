'use strict'
const {limits,tests,tally,matrix}=require('./event_floor.cjs'),a=require('node:assert/strict')
// Replace floating rate comparisons with a product using the reduced decimal fraction.
let checks=0,reject=0
for(let w=1;w<=4096;w++){
  let x=70093866270720n*BigInt(w)
  const l=limits(w)
  a.deepEqual(l,[Number((625n*x-1n)/1444864000n),Number(x/3352000n)])
  for(const b of l)for(const u of [-2,-1,0,1,2]){
    const t=BigInt(b+u)
    a.deepEqual(tests(w,b+u),[625n*x>1444864000n*t,x>=3352000n*t])
    checks++
  }
}
for(const w of [1,4])for(const [i,b]of limits(w).entries()){
  const z=[0,500,1000,10000,20000,50000],m=matrix()
  for(const s of z)for(const u of [-1,0,1])tally(m,w,b+s+u)
  a.deepEqual(m[i],[2,5,8,11,14,17]);checks+=18
}
for(const value of [50000,1400000000,NaN,Infinity,30335648.01,'30335648',false,null]){
  a.throws(()=>tally(matrix(),1,value));reject++
}
for(const w of [0,-1,NaN,4.5,'4']){a.throws(()=>tests(w,30335648));reject++}
console.log('Event budgets and rejections',checks,reject)
