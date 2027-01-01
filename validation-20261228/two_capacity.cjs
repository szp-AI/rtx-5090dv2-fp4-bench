'use strict'
// Exhaustive SM patterns and integer bisection on packet and free-mix conditions.
const fs=require('node:fs'),a=require('node:assert/strict'),crypto=require('node:crypto'),path=require('node:path')
const model=require('./two_intervals.cjs')
const dir=path.join(__dirname,'two_capacity.json')
const ref='f5c841c4922aca5f77d121d2b2b0158430afa5c05997598067c422fa8e5009ef'
const data=JSON.parse(fs.readFileSync(dir)),t=model.threshold()
const layouts=process.argv[2]?original(process.argv[2]):{
 q0:[510,128,134],a60:[170,256,172],a69:[170,256,182],xv32O3:[170,256,190]}
function original(folder){
 const r=fs.readFileSync(path.join(folder,'r143','plan143.json'))
 a.equal(crypto.createHash('sha256').update(r).digest('hex'),ref)
 const q=JSON.parse(r)
 a.equal(q.packet_ops,4*t.unit_ops)
 return Object.fromEntries(Object.entries(q.arms).map(([k,g])=>[k,[g.grid,g.nt,g.reg]]))
}
function last(bound,test){
 let a0=1,b0=bound
 a(test(a0)&&!test(b0))
 while(a0+1<b0){
    const m=Math.floor((a0+b0)/2)
    if(test(m))a0=m;else b0=m
 }
 return a0
}
function verify(key){
 const geometry=layouts[key]
 const [g,w,r]=geometry,[q,h,s]=layouts.q0
 a.equal(g,170);a.equal(q/g,3)
 const feasible=[]
 for(let i=0;i*w<=1536;i++){
   for(let j=0;i*w+j*h<=1536;j++){
     if(i*w*r+j*h*s<=65536)feasible.push([i,j])
   }
 }
 a.equal(Math.max(...feasible.map(x=>x[0])),1)
 const empty=Math.max(...feasible.filter(x=>!x[0]).map(x=>x[1]))
 const mixed=Math.max(...feasible.filter(x=>x[0]).map(x=>x[1]))
 a.equal(empty,3)
 const units=Math.max(...feasible.map(([i,j])=>3*i+j))
 const max_factor=units===3?['1','1']:[String(units),'3']
 const weight=empty-mixed,quartet_in_thirds=[]
 // Fill time with mixed blocks first. Residual time may hold only baseline blocks.
 for(let n=1;n<=256;n++)for(let i=0;i<=n;i++){
   const valid=thirds=>thirds>=i*3&&mixed*i*3+empty*(thirds-i*3)>=(n-i)*9
   let low=0,high=3*n
   a(valid(high))
   while(low+1<high){
     const mid=Math.floor((low+high)/2)
     if(valid(mid))high=mid;else low=mid
   }
   a(9*n<=units*high)
   if(n===4)quartet_in_thirds.push(high)
 }
 const B=t.budget_ns,d=t.best_one_ns
 const fixed_max_candidate_ns=last(B,u=>3*u<=B && 3*d<=mixed*(3*u)+empty*(B-3*u))
 const any_mix_max_candidate_ns=last(B,u=>feasible.some(([i,j])=>
    BigInt(t.unit_ops)*BigInt(i*3*d+j*u)>=3352000n*3n*BigInt(d)*BigInt(u)))
 const max_milli_tops=Math.floor(t.unit_ops*units/(3*d))
 return {geometry,registers:[w*r,w*r+h*s],feasible,weight,max_factor,quartet_in_thirds,
         fixed_max_candidate_ns,any_mix_max_candidate_ns,max_milli_tops}
}
const programs=Object.fromEntries(['a60','a69','xv32O3'].map(k=>[k,verify(k)]))
a.deepEqual(data,{schema:'r143-resource-1',r143:ref,reference:layouts.q0,unit_ops:t.unit_ops,
     modeled_min_ns:t.best_one_ns,target_ns:t.budget_ns,measurement:null,programs})
console.log('Conditional resource sets verified, 99456 integer mixtures')
