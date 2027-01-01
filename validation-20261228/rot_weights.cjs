'use strict'
// Independent optimality check using the supplied integer dual certificate.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const {schedule,digest,possible}=require('./rot_order.cjs')
const plan=()=>JSON.parse(fs.readFileSync(path.join(__dirname,'rot_weights.json')))
const seq=schedule('six').slice(6),tr=t=>t[3]==='pick'
function strata(block,k){
 const hist=block.map((t,i)=>{
   if(t[0]!=='probe'||i<k)return null
   let word=0
   for(let n=i-k;n<i;n++)word=2*word+Number(tr(block[n]))
   return word
 })
 const keys=[...new Set(hist.filter(v=>v!==null))].sort((x,y)=>x-y).filter(code=>
   [true,false].every(g=>block.some((r,i)=>hist[i]===code&&tr(r)===g)))
 return {hist,keys,index:block.flatMap((r,i)=>keys.includes(hist[i])?[i]:[])}
}
function verify(k,cell,m){
 const block=seq.slice(84*m,84*(m+1))
 const {keys,index,hist}=strata(block,k)
 a.equal(keys.length,k===11?2:3)
 a.equal(cell.available,index.length)
 a.equal(cell.lambda_n.length,6);a.equal(cell.weights.length,18)
 a([cell.den,...cell.lambda_n,...cell.weights].every(Number.isSafeInteger))
 const d=BigInt(cell.den),y=cell.lambda_n.map(BigInt)
 a(d>0n);a.equal(cell.positive,cell.weights.filter(t=>t>0).length)
 let rank=0,l2=0n
 const checks=[[0n,0n,0n,0n,0n],[0n,0n,0n,0n,0n]]
 const totals={q0:0n,q0_repeat:0n}
 for(const [i,r]of block.entries()){
   if(r[0]!=='probe')continue
   const w=BigInt(cell.weights[rank++]);a(w>=0n)
   if(!index.includes(i)){a.equal(w,0n);continue}
   const group=Number(tr(r)),sign=group?1n:-1n,t=BigInt((i-3)/4),axis=keys.indexOf(hist[i])
   const alias=r[3]==='q0'?1n:group?0n:-1n
   let z=y[1-group]
   if(axis)z+=sign*y[1+axis]
   z+=sign*t*(y[keys.length+1]+y[keys.length+2]*t)
   if(k===11)z+=alias*y[5]
   a.equal(w,z>0n?z:0n)
   l2+=w*w
   const q=checks[group];q[axis]+=w;q[3]+=t*w;q[4]+=t*t*w
   if(!group)totals[r[3]]+=w
 }
 a.equal(rank,18)
 a.deepEqual(checks[0],checks[1])
 a.equal(checks[0][0]+checks[0][1]+checks[0][2],d)
 if(k===11)a.equal(totals.q0,totals.q0_repeat)
 a.equal(l2,d*(y[0]+y[1]))
}
function floor(a,b){
 if(b<=0n)throw Error('denominator')
 const v=a<0n?-((-a+b-1n)/b):a/b
 const z=Number(v)
 if(!Number.isSafeInteger(z))throw Error('range')
 return z
}
function project(cells,costs){
 a.equal(cells.length,12);a.equal(costs.length,1008)
 return [0,1].map(d=>{
   let control=0n,trial=0n,den=1n
   for(let i=d;i<12;i+=2){
     const q=cells[i];let l=0n,r=0n,j=0
     for(let k=i*84;k<i*84+84;k++)if(seq[k][0]==='probe'){
        const z=BigInt(costs[k])*BigInt(q.weights[j++])
        if(tr(seq[k]))r+=z;else l+=z
     }
     a.equal(j,18);a(l>0n&&r>0n)
     control=control*BigInt(q.den)+l*den;trial=trial*BigInt(q.den)+r*den;den*=BigInt(q.den)
   }
   const gap=control-trial
   return {control_ns_floor:floor(control,den*6n),candidate_ns_floor:floor(trial,den*6n),
      faster:gap>0n,gain_ppm_floor:floor(gap*1000000n,trial),relative:gap*25000n>trial*561n}
 })
}
function evaluate(rows,mode,pick){
 a(possible(mode).includes(pick))
 a.deepEqual(rows.map(v=>[v.phase,v.index,v.side,v.tag,v.count]),schedule(mode,pick))
 const p=plan(),tail=rows.slice(-1008),out={}
 for(const key in p.plans){
   const x=p.plans[key];x.forEach((v,j)=>verify(Number(key),v,j))
   out[key]={}
   for(const k of ['wall_ns','event_ns'])out[key][k]=project(x,tail.map(r=>r[k]))
 }
 return out
}
function check(p){
 a.equal(p.schema,'holdout-diagnostic-1');a.equal(p.qualified,null)
 a.deepEqual(Object.keys(p.plans),['11','15'])
 const n=[]
 for(const [k,x]of Object.entries(p.plans)){
   a.equal(x.length,12);x.forEach((v,j)=>verify(Number(k),v,j))
   n.push(x.reduce((s,v)=>s+v.positive,0))
   for(const gap of [0,3000000]){
     const c=seq.map((t,j)=>{
        const b=Math.floor(j/84),i=j%84
        const h=i>=Number(k)?seq.slice(j-Number(k),j).map(u=>Number(tr(u))):[]
        const v=parseInt(digest(JSON.stringify([b,h])).slice(0,5),16)
        return 124000000+v+(b+1)*(31*i+5*i*i)-(tr(t)?gap:0)
     })
     for(const y of project(x,c))a.equal(y.control_ns_floor-y.candidate_ns_floor,gap)
   }
 }
 const raw=Array.from({length:12},(_,j)=>({den:12,
    weights:seq.slice(84*j,84*j+84).filter(t=>t[0]==='probe').map(t=>tr(t)?2:1)}))
 for(const k of [7,8,12,16]){
   const c=seq.map((_,i)=>124000000+(i>=k&&tr(seq[i-k])?7000000:0))
   for(const [key,x]of Object.entries({raw,...p.plans}))a.deepEqual(project(x,c),p.synthetic[k][key])
 }
 const v=strata(seq.slice(0,84),16)
 a.deepEqual(v.index,p.limit16);a.equal(v.index.length,2)
 a(tr(seq[v.index[0]])!==tr(seq[v.index[1]]))
 return n
}
if(require.main===module){
 const p=plan();console.log('Checked integer dual and timings',check(p))
 let rejected=0
 for(const key in p.plans)for(const [i,t]of p.plans[key].entries()){
   for(const field of ['weights','lambda_n'])for(let j=0;j<t[field].length;j++){
     const x=structuredClone(t);x[field][j]++
     a.throws(()=>verify(Number(key),x,i));rejected++
   }
 }
 console.log('Altered weight and multiplier cells rejected',rejected)
}
module.exports={evaluate,verify,check,project}
