'use strict'
// Independent schedule from indices, followed by an exhaustive search with
// actual predecessor assignments. No clock, driver or hardware input.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict')
const digest=x=>require('node:crypto').createHash('sha256').update(x).digest('hex')
const abc=['ABC','ACB','BAC','BCA','CAB','CBA']
function possible(mode){
 a(['six','mosaic'].includes(mode))
 return [...(mode==='six'?'hp':'cmpu')].flatMap(t=>[64,128,256,512].map(x=>t+x)).sort()
}
function schedule(mode,pick='pick'){
 a(possible(mode).includes(pick)||pick==='pick')
 const tags=['q0','q0_repeat',pick],seq=[]
 const put=(k,x,y,t,count)=>seq.push([k,x,y,t,count])
 tags.forEach(t=>put('layout',0,-1,t,1))
 if(mode==='mosaic')for(let j=0;j<60;j++)put('scale',8+Math.floor(j/3),-1,tags[j%6>2?j%3:2-j%3],1)
 tags.slice().reverse().forEach(t=>put('warmup',1,-1,t,1))
 const run='AABCCBAB BCAACBCCABBAC'.replace(' ','')
 a.equal(run.length,21)
 for(let i=0;i<1008;i++){
   const set=Math.floor(i/168),direction=Math.floor(i/84)%2,g=Math.floor(i/4)%21,p=i%4
   const k=direction?14-7*Math.floor(g/7)+g%7:g
   const c=p===3?run[k]:'ABC'[p]
   const tag=tags['ABC'.indexOf(abc[set]['ABC'.indexOf(c)])]
   put(p!==3?'lead'+(p+1):g%7===0?'bridge':'probe',set+2,direction,tag,4)
 }
 return seq
}
function audit(mode,pick,seq){
 const tags=['q0','q0_repeat',pick],short=mode==='six'?6:66
 a.deepEqual(seq,schedule(mode,pick))
 const seen=new Map(),histories=new Map()
 const total=seq.reduce((s,r)=>s+r[4],0)
 function add(m,k){m.set(k,(m.get(k)??0)+1)}
 function equal(p,want,v){a.equal(p.size,want);for(const x of p.values())a.equal(x,v)}
 const lev=new Map()
 const idx=[]
 for(let i=short;i<seq.length;i++){
   const [phase,x,y,t,n]=seq[i]
   a.equal(n,4);add(lev,t)
   if(phase!=='probe')continue
   const before=seq.slice(i-7,i)
   a.equal(before.length,7)
   a(before.every(([_,u,v,,w])=>u===x&&v===y&&n===w))
   a.deepEqual(before.slice(0,3),before.slice(4))
   a.equal(new Set(before.slice(0,3).map(z=>z[3])).size,3)
   add(histories,JSON.stringify([x,y,t,before.map(q=>q[3])]))
   add(seen,JSON.stringify([(i-short)%168,t]))
   idx.push([t,(i-short)%168,x,y,seq[i-4][3]])
 }
 equal(lev,3,336);equal(seen,108,2);equal(histories,108,2)
 const powers=(xs,t)=>[0,1,2,3].map(n=>xs.reduce((s,v)=>s+(v[0]===t?v[1]**n:0),0))
 let moment=null
 for(let j=2;j<8;j++){
   const z=idx.filter(v=>v[2]===j)
   a.equal(z.length,36)
   for(let i=0;i<18;i++){
     a.equal(z[i][0],z[35-i][0]);a.equal(z[i][1]+z[35-i][1],174)
   }
   for(const t of tags){
     const p=powers(z,t);if(moment)a.deepEqual(moment,p);moment=p
   }
   for(const half of [0,1]){
     const sub=z.filter(v=>v[3]===half),counts=new Map(),triples=new Set()
     for(let i=0;i<18;i+=3){
       const s=sub.slice(i,i+3).map(u=>'ABC'[tags.indexOf(u[0])]).join('')
       triples.add(s)
     }
     a.deepEqual([...triples].sort(),abc)
     for(const v of sub)add(counts,JSON.stringify([v[4],v[0]]))
     equal(counts,9,2)
     for(const t of tags){
       a.deepEqual(powers(sub.map(([name],j)=>[name,j]),t).slice(0,3),[6,51,595])
       a.deepEqual(powers(sub.map(([name,i])=>[name,i%84]),t).slice(0,3),[6,270,15566])
     }
   }
 }
 return {body:seq.length-short,full:total-3,history_cells:histories.size,labels:3,pair_moments:moment,
   per_slot:2,predecessor_count:2,prior_jobs:28,qualification:null,rows:seq.length,scored_batches:idx.length,
   scored_jobs:idx.length*4,sequence_sha:digest(JSON.stringify(seq)),short,slots:seen.size,
   units_per_role:idx.length*4/3,words:4177920*total,work:total}
}
function* perm(left,word='ABC'){
 if(!left.length){yield word;return}
 for(const tag of left)yield* perm(left.filter(t=>t!==tag),word+tag)
}
function* placements(k,start=1){
 if(!k){yield [];return}
 for(let i=start;i<=17;i++)for(const rem of placements(k-1,i))yield [i,...rem]
}
function assignments(s,extras){
 const bridges=[0,...extras],answers=[]
 for(let seed=0;seed<3**bridges.length;seed++){
   let pos=0,previous=null
   const table=Array(9).fill(0)
   for(let i=0;i<18;i++){
     while(pos<bridges.length&&bridges[pos]===i){previous=Math.floor(seed/3**pos)%3;pos++}
     const now=s.charCodeAt(i)-65
     table[previous*3+now]++
     previous=now
   }
   if(table.every(k=>k===2))answers.push(seed)
 }
 return answers
}
function search(){
 const options=[],tested=[]
 for(let k=0;k<=2;k++){
   const stats=[0,0,0,0,0]
   for(const s of perm(abc.slice(1)))for(const pad of placements(k)){
     stats[0]++
     const orders=[0,0,0],squares=[0,0,0],raw=[0,0,0]
     let slot=1,j=0
     for(let i=0;i<18;i++){
       while(j<k&&pad[j]===i){j++;slot++}
       const h=s.charCodeAt(i)-65
       orders[h]+=slot;squares[h]+=slot*slot;raw[h]+=i*i
       slot++
     }
     if(new Set(raw).size>1)continue;stats[1]++
     if(new Set(orders).size>1)continue;stats[2]++
     if(new Set(squares).size>1)continue;stats[3]++
     const values=assignments(s,pad)
     if(!values.length)continue
     a.equal(values.length,1)
     stats[4]++;options.push([s,pad])
   }
   tested.push(stats)
 }
 return {tested,options,raw_factor:6}
}
if(require.main===module){
 const result=JSON.parse(fs.readFileSync(path.join(__dirname,'rot_order.json')))
 a.deepEqual(search(),result.enumeration)
 let n=0
 for(const mode of ['six','mosaic']){
   a.deepEqual(audit(mode,'pick',schedule(mode)),result.layouts[mode])
   for(const pick of possible(mode)){
     const s=schedule(mode,pick)
     const proof=audit(mode,pick,s);n++
     a.deepEqual({...proof,sequence_sha:0},{...result.layouts[mode],sequence_sha:0})
   }
 }
 console.log('Rotation enumeration',n,'layouts',result.enumeration.tested.map(z=>6*z[4]))
}
module.exports={possible,schedule,audit,search,digest}
