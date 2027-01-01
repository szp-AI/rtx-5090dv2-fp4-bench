'use strict'
const ok=require('node:assert/strict'),fs=require('node:fs')
function value(t){
 ok(Number.isSafeInteger(t)&&t>=0&&t<1200000000)
 const n=1e6*Math.fround(t/1e6),whole=Math.floor(n)
 ok.equal(n-whole===0.5?whole+(whole%2):Math.round(n),t)
}
function audit(tag,t,v){
 const edges=[]
 function edge(a,b,d){edges.push([a,b,d])}
 function span(a,b,n){
  value(n)
  edge(a,b,n+2000);edge(b,a,Math.min(2000-n,0))
 }
 ok(t>0);span(0,9,t)
 ok(Array.isArray(v)&&v.length===4)
 for(let j=0;j<4;j++){
   const [a,b,length,trailing]=v[j],x=2*j+1
   ok(Array.isArray(v[j])&&v[j].length===4&&length>0)
   span(0,x,a);span(0,x+1,b);span(x,x+1,length);span(x+1,9,trailing)
 }
 const dual=tag.startsWith('P/')
 edge(5,2,0);edge(7,6,0)
 if(!dual){edge(3,2,0);edge(5,4,0)}
 function distance(a,backward=false){
   const d=Array(10).fill(Infinity)
   d[a]=0
   for(let j=0;j<10;j++){
     let changed=false
     for(const [x,y,w] of edges){
       const from=backward?y:x,to=backward?x:y
       if(d[from]+w<d[to]){d[to]=d[from]+w;changed=true}
     }
     if(!changed)return d
   }
   throw Error('event order')
 }
 const top=distance(0),bottom=distance(0,true).map(t=>-t)
 if(!dual)return [0,0]
 function common(early,late){
   return [2,6,8].reduce((sum,i)=>sum+Math.max(0,Math.min(late[i],late[4])-Math.max(early[i-1],early[3])),0)
 }
 const low=common(top,bottom),high=Math.min(common(bottom,top),distance(3)[4])
 ok(0<=low&&low<=high)
 return [low,high]
}
if(require.main===module){
 const [label,scenes]=JSON.parse(fs.readFileSync(0,'utf8'))
 ok.equal(label,'synthetic event log')
 let fail=0
 ok.equal(scenes.length,10)
 for(const [name,t,rows,expected] of scenes){
  ok.deepEqual(audit(name,t,rows),expected)
  for(const set of rows)for(let j=0;j<4;j++){
   const keep=set[j]
   set[j]=keep+1000000
   ok.throws(()=>audit(name,t,rows));fail++
   set[j]=keep
  }
  ok.throws(()=>audit(name,t+1000000,rows));fail++
  if(name.startsWith('P/')){ok.throws(()=>audit('Q',t,rows));fail++}
 }
 ok.equal(fail,173)
 console.log('Independent event graph checks, rejected',fail,'synthetic variations')
}
module.exports={audit,value}
