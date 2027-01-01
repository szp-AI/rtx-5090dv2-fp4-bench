'use strict'
// Independent series, independent inverse and integer comparisons.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const D=10n**24n,W=2n**53n,T=3590n,group=[1,2,4,8]
const okay=v=>Number.isSafeInteger(v)&&v>=0
const more=10n**20n,scale=D*more
function log(a0,b0){
 // log(a0/b0) = sum (1-b0/a0)^i/i. Each division is rounded down.
 const x=a0-b0,n=144n
 a(x>0n&&x*2n<=a0)
 let u=1n,v=1n,sum=0n
 for(let i=1n;i<=n;i++){
   u*=x;v*=a0
   sum+=scale*u/(v*i)
 }
 const tail=2n*scale*u*x/(a0*v*(n+1n))+1n
 return [sum,sum+n+tail]
}
function certify(q){
 const k=q[0]/more
 a(k*more<q[0]&&q[1]<(k+1n)*more)
 return k
}
const L=certify(log(400n,283n)),B=certify(log(2n,1n).map((x,i)=>6n*x+2n*log(5n,4n)[i]))
const work=T*117n*10n**12n*D
function first(pred){
 let lo=-1n,hi=1n
 while(!pred(hi))hi*=2n
 while(hi-lo>1n){
   const q=(hi+lo)/2n
   if(pred(q))hi=q;else lo=q
 }
 return hi
}
function same(fn){
 const k=fn(0n);a.equal(k,fn(1n));a(k<=BigInt(Number.MAX_SAFE_INTEGER))
 return Number(k)
}
function limit(i,c){
 a(Number.isInteger(i)&&i>=1&&i<=19&&group.includes(c))
 const t=work*BigInt(i)
 return same(j=>first(k=>((L+j)*k+(B+j)*BigInt(c))*W>t)-1n)
}
function assess(i,c,k){
 a(okay(k))
 const q=limit(i,c)
 const t=work*BigInt(i)
 const upper=same(j=>first(r=>r*t>=((L+j)*BigInt(k)+(B+j)*BigInt(c))*40000n*W))
 const decades=same(j=>{
    const n=2n*(t-(L+j)*BigInt(k)*W)
    if(n<=0n)return 0n
    return first(m=>(B+j)*W*BigInt(c)*m>n)-1n
 })
 const crossed=k<=q
 a.equal(upper<=40000,crossed);a.equal(decades>=2,crossed)
 return {c,limit:q,upper_centi_th:upper,log10_floor:decades,crossed}
}
function protocol(){
 const steps=Array.from({length:19},(_,n)=>({hour:n+1,maximum:group.map(c=>limit(n+1,c))}))
 return {schema:'prl-count-monitor-1',work:String(W),target:400,reference:283,seconds_per_hour:3590,
    max_hours:19,primary:8,sizes:group,inverse_risk:100,denominator:String(D),
    log_ratio_floor:String(L),log_threshold_floor:String(B),steps,
    credit:['accepted','stale','invalid','errors'],hard_stop:true,grade:null}
}
function series(input){
 a(Array.isArray(input)&&input.length<=19)
 const stopped_before=input.includes(null)?input.indexOf(null)+1:null
 if(stopped_before!==null)a.equal(stopped_before,input.length)
 const history=[]
 let accepted=0,credited=0
 for(const row of input){
    if(row===null)break
    a(Array.isArray(row)&&row.length===4&&row.every(okay))
    accepted+=row[0];credited+=row.reduce((s,v)=>s+v,0)
    const step=history.length+1
    history.push({step,accepted,credited,tests:group.map(c=>assess(step,c,credited))})
 }
 const first_crossing=Object.fromEntries(group.map((c,i)=>[c,history.find(x=>x.tests[i].crossed)?.step??null]))
 return {schema:'prl-count-prefix-1',accepted,credited,first_crossing,covered:history.length,history,
      stopped_before,grade:null,settlement:null}
}
function verify(){
 const q=protocol()
 a.deepEqual(q,JSON.parse(fs.readFileSync(path.join(__dirname,'prl_expect.json'))))
 let checks=0
 for(const {hour,maximum}of q.steps)for(const [j,c]of group.entries()){
    for(let k=maximum[j]-3;k<=maximum[j]+3;k++){a.equal(assess(hour,c,k).crossed,k<=maximum[j]);checks++}
 }
 for(const seq of [false,[[0,0,1,true]],[null,null],[[1,0,1]],[[-1,1,1,1]],Array(20).fill([0,0,0,0])])
    a.throws(()=>series(seq))
 return checks
}
if(require.main===module){
 console.log('Sequential boundary controls',verify())
 if(process.argv[2]==='--pipe'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'))
    for(const [i,c,k,r]of cases)a.deepEqual(assess(i,c,k),r)
    console.log('Two-path precision',cases.length)
 }
}
module.exports={assess,series,protocol,verify}
