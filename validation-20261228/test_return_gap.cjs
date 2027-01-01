'use strict'
const a=require('node:assert/strict'),fs=require('node:fs')
const core=require('./return_gap.cjs')
function solve(rows){
 let m
 try{m=rows.map(([a,b])=>core.closure(a,b))}catch{return null}
 const early=[],late=[],ranges=[]
 let v=[0,0,0]
 for(let i=0;i<m.length;i++){
    const point=core.lower(m[i],rows[i][2],rows[i][3],v)
    if(point.at(-1)>rows[i][4])return null
    early.push(point);v=[point[1],point[3],point[5]]
 }
 v=[Infinity,Infinity,Infinity]
 for(let i=m.length-1;i>=0;i--){
    const point=core.upper(m[i],rows[i][4],v)
    late.unshift(point);v=[point[0],point[2],point[4]]
 }
 for(let i=1;i<m.length;i++){
    ranges.push(core.pair(m[i-1],m[i],early[i-1],late[i-1],early[i],late[i]))
 }
 return {early,late,ranges}
}
const [pairs,report]=JSON.parse(fs.readFileSync(0,'utf8'))
let valid=0
for(const [q,oracle]of pairs){
 const v=solve(q)
 a.deepEqual(v,oracle)
 if(v)valid++
}
a.equal(valid,report[0]);a.equal(pairs.length-valid,report[1])
console.log('Six events per job, discrete exhaustive controls',report)
