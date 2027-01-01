'use strict'
// Direct residual network algorithm. Separate evidence for each extreme.
// Every event offset is an integer number of nanoseconds.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const pub=fs.existsSync(path.join(__dirname,'event_floor.json'))?__dirname:path.join(__dirname,'..','public')
const metrics=['overlap','union','uncovered','left','right','bracket']
const labels=['Q',...['a60','a69','xv32O3'].flatMap(k=>['S/'+k,'A/'+k,'P/'+k])]
function ms(n){
 const x=Math.fround(n/1e6)*1e6,b=Math.floor(x)
 return x-b===0.5?b+b%2:Math.round(x)
}
function edges(dual,time,spans,tol){
 a.equal(typeof dual,'boolean')
 a(Number.isInteger(tol)&&tol>=0&&tol<=2000)
 const graph=[]
 function interval(x,y,ns){
   a(Number.isSafeInteger(ns)&&ns>=0&&ns<1200000000&&ms(ns)===ns)
   graph.push([x,y,ns+tol],[y,x,Math.min(0,tol-ns)])
 }
 a(time>0);interval(0,9,time)
 a(Array.isArray(spans)&&spans.length===4)
 for(let i=0;i<4;i++){
   const x=1+2*i
   a(Array.isArray(spans[i])&&spans[i].length===4)
   const [start,end,length,tail]=spans[i];a(length>0)
   interval(0,x,start);interval(0,x+1,end);interval(x,x+1,length);interval(x+1,9,tail)
 }
 graph.push([5,2,0],[7,6,0])
 if(!dual)graph.push([3,2,0],[5,4,0])
 return graph
}
function check(x,g){
 a(Array.isArray(x)&&x.length===10&&x.every(Number.isSafeInteger)&&x[0]===0)
 for(const [i,j,t]of g)a(x[j]-x[i]<=t)
}
function cost(x){
 const overlap=[[1,2],[5,6],[7,8]].reduce((t,[u,v])=>t+Math.max(0,Math.min(x[4],x[v])-Math.max(x[u],x[3])),0)
 const right=x[4]-x[3],left=x[2]+x[6]+x[8]-x[1]-x[5]-x[7]
 const union=left+right-overlap
 return {overlap,right,left,union,uncovered:x[9]-union,bracket:x[9]}
}
function* schedules(left,right,row){
 if(!left.length&&!right.length){yield [...row,9];return}
 if(left.length)yield* schedules(left.slice(1),right,[...row,left[0]])
 if(right.length)yield* schedules(left,right.slice(1),[...row,right[0]])
}
function stencil(order){
 const where=Array.from({length:10},(_,i)=>order.indexOf(i)),result=metrics.map(()=>Array(10).fill(0))
 // Sum indicator lengths on time cells without relying on event durations.
 for(let i=0;i<9;i++){
   const left=[1,5,7].some(k=>where[k]<=i&&where[k+1]>i)
   const right=where[3]<=i&&where[4]>i
   const x=[left&&right,left||right,!left&&!right,left,right,true]
   for(let h=0;h<6;h++)if(x[h]){result[h][order[i]]--;result[h][order[i+1]]++}
 }
 return result
}
function shortest(g,origin){
 const dist=Array(12).fill(Infinity),back=Array(12).fill(-1)
 dist[origin]=0
 for(let round=0;round<12;round++){
   let changed=false
   for(let k=0;k<g.length;k++){
     const [i,j,c,cap]=g[k]
     if(cap!==0&&dist[i]+c<dist[j]){
       changed=true;dist[j]=dist[i]+c;back[j]=k
     }
   }
   if(!changed)return {dist,back}
 }
 return null
}
function bound(edges,sign,terms){
 const g=[]
 function connect(i,j,c,cap){
    g.push([i,j,c,cap],[j,i,-c,0])
 }
 for(const [i,j,c]of edges)connect(i,j,c,20)
 let units=0
 for(const [k,x]of terms.entries()){
   const s=sign*x
   if(s<0)connect(10,k,0,-s)
   if(s>0){connect(k,11,0,s);units+=s}
 }
 let total=0
 for(let n=0;n<units;n++){
   const {dist,back}=shortest(g,10)
   a(Number.isFinite(dist[11]))
   total+=dist[11]
   let at=11,count=0
   while(at!==10){
      const k=back[at]
      a(k>=0&&g[k][3]>0&&count++<12)
      g[k][3]--;g[k^1][3]++
      at=g[k][0]
   }
 }
 const time=shortest(g,0).dist.slice(0,10)
 check(time,edges)
 a.equal(terms.reduce((s,c,j)=>s+c*time[j],0),sign*total||0)
 return [sign*total||0,time]
}
function simple(dual,g){
 if(!dual)return [0,0]
 const d=shortest(g,0).dist
 const reverse=shortest(g.map(([i,j,c])=>[j,i,c]),0).dist
 let l=0,h=0
 for(const x of [1,5,7]){
   l+=Math.max(0,Math.min(-reverse[4],-reverse[x+1])-Math.max(d[3],d[x]))
   h+=Math.max(0,Math.min(d[4],d[x+1])-Math.max(-reverse[3],-reverse[x]))
 }
 return [l,Math.min(h,shortest(g,3).dist[4])]
}
function solve(dual,ns,spans,tol=2000){
 const g=edges(dual,ns,spans,tol)
 a(shortest(g,0))
 const original=simple(dual,g)
 const bounds={},witness={}
 for(const k of metrics){bounds[k]=[Infinity,-Infinity];witness[k]=[null,null]}
 let orders=0
 for(const order of schedules([1,2,5,6,7,8],[3,4],[0])){
    if(!dual&&order.some((t,i)=>i!==t))continue
    const sub=g.concat(order.slice(1).map((id,j)=>[id,order[j],0]))
    if(!shortest(sub,0))continue
    orders++
    const vars=stencil(order)
    metrics.forEach((k,i)=>{
       for(let side=0;side<2;side++){
         const factor=2*side-1
         const [v,x]=bound(sub,factor,vars[i])
         a.equal(cost(x)[k],v)
         if(factor*v>factor*bounds[k][side]){
            bounds[k][side]=v;witness[k][side]=x
         }
       }
    })
 }
 a(orders>0&&bounds.overlap[0]>=original[0]&&bounds.overlap[1]<=original[1])
 return {orders,bounds,witness,original,measurement:null}
}
function review(packet){
 a(labels.includes(packet.tag))
 return solve(packet.tag.startsWith('P/'),packet.event_ns,packet.spans)
}
function threshold(){
 const bytes=fs.readFileSync(path.join(pub,'event_floor.json'))
 const d=JSON.parse(bytes),[one,many]=d.widths
 a.equal(d.unit_ops,510*128*64*2*128*65536)
 a.equal(one.batch,1);a.equal(many.batch,4);a(one.min_ns*4<=many.min_ns)
 const max=Math.floor(4*d.unit_ops/3352000)
 const time=3*one.min_ns
 return {unit_ops:d.unit_ops,target:3352,budget_ns:max,event_count:d.events,best_one_ns:one.min_ns,
    required_triplet_tops:3352*.75,optimistic_ns:time,shortfall_ns:time-max,min_reduction_ppm:Math.ceil(1e6*(time-max)/time),
    best_milli_tops:Math.floor(4*d.unit_ops/time),source:crypto.createHash('sha256').update(bytes).digest('hex')}
}
if(require.main===module){
 if(process.argv.length===2)console.log('Conditional only',threshold())
 else {
    a(process.argv.length===4&&process.argv[2]==='--packet')
    console.log(JSON.stringify(review(JSON.parse(fs.readFileSync(process.argv[3])))))
 }
}
module.exports={review,solve,threshold,edges,cost,check,metrics,labels,ms}
