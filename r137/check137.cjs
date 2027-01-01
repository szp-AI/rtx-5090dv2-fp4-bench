'use strict'
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict')
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r134'))?'..':'../release')
const load=(n,f)=>require(path.join(root,'r'+n,f))
const read=(n,f)=>fs.readFileSync(path.join(n?path.join(root,'r'+n):__dirname,f))
const digest=v=>crypto.createHash('sha256').update(v).digest('hex')
const previous=load(106,'check106.cjs').plan(),old=load(134,'check134.cjs')
const {valid}=require('./clock137.cjs'),fit=load(87,'score87.cjs'),sign=load(92,'check92.cjs')
const range=n=>Array.from({length:n},(_,i)=>i)
const sum=v=>v.reduce((a,b)=>a+b,0)
const nat=(v,lo=0,hi=Number.MAX_SAFE_INTEGER)=>assert(Number.isSafeInteger(v)&&lo<=v&&v<=hi)
function near(a,b){
 if(typeof a==='number'){
   if(Number.isSafeInteger(a))return assert.equal(a,b)
   return assert(Number.isFinite(b)&&Math.abs(a-b)<=1e-12*Math.max(1,Math.abs(a)))
 }
 if(a===null||typeof a!=='object')return assert.equal(a,b)
 assert.equal(Array.isArray(a),Array.isArray(b))
 assert.deepEqual(Object.keys(a).sort(),Object.keys(b).sort())
 for(const k of Object.keys(a))near(a[k],b[k])
}
const direct=t=>t[0]==='g'?'c'+t.slice(1):t
const base=['q0','xv32O3'],lengths=[1,16,24,31,32,64]
const tags=[...base,...lengths.map(n=>'c'+n),...lengths.map(n=>'g'+n)]
const nominees=[['g1','g31','g64'],['g16','g24','g32']]
const panels=nominees.map(v=>[...base,...v.flatMap(t=>[direct(t),t])])
const keys=Object.fromEntries(tags.map(t=>[t,previous.keys[direct(t)]]))
const ops=70093866270720n,clocks=['wall_ns','inside_ns','event_ns']
const columns='phase index slot tag include_start begin_ns submit_ns submitted_ns end_ns checked_ns event_ns wall_ns inside_ns launches submissions graph_index words grid nt'.split(' ')
const first=42,draw=810,profile=1674,end=1866
const graph=JSON.parse(read(136,'chains136.json'))
function schedule(){
 const layout=[],balanced=[],order=[]
 for(let i=0;i<3;i++)tags.forEach((t,j)=>layout.push([i?'warm':'layout',i,j,t]))
 for(let i=0;i<6;i++){
   for(const n of [i%2,1-i%2]){
     const j=n===0?i:5-i
     const one=fit.seq.map(v=>panels[n][(3*j+(1+2*(j%4))*v)%8])
     order.push({index:i+3,mode:'EATRW',tags:one.concat(one.toReversed()),panel:n})
     const width=balanced.length%128
     for(let r=0;r<8;r++)for(const [k,offset] of fit.seq.entries()){
        const t=panels[n][(3*j+(1+2*(j%4))*(offset+r))%8]
        balanced.push(['plain',i+3,width+r*8+k,t])
     }
   }
 }
 const parents=Object.fromEntries([134,136].map(n=>[n,digest(read(n,'SHA256SUMS'))]))
 const q={parents,commands:old.id(graph),keys,arms:previous.arms,outputs:previous.outputs,controls:base,nominees,panels,
    layout,balanced,assignments:previous.draws,order,clocks,words:4177920,logical_ops:Number(ops),
    instructions:2139095040,marker:123,setup_cases:54,nodes:1350,edges:1296,
    rule:{...previous.rule,primary_controls:3,same_command_required:true},previously_selected:false,count:end,continuous_result:null}
 assert.equal(old.id(q),'beba612cbe1f6c3bd624b2f01046438dd75071b4a3544930dcd3c565d2bed26f')
 assert.equal(read(0,'design137.txt').toString(),old.id(q)+'\n')
 return q
}
const q=schedule()
function choose(rows){
 return nominees.map(list=>{
   const scores=list.map(tag=>{
     const set=rows.filter(v=>v.tag===tag)
     assert.equal(set.length,48)
     return Math.max(...clocks.map(k=>sum(set.map(r=>r[k]))))
   })
   return list[scores.indexOf(Math.min(...scores))]
 })
}
function comparisons(tag){return [...base,direct(tag)]}
function build(b,start){
 assert.deepEqual(Object.keys(b).sort(),'build edges end nodes start sync upload'.split(' '))
 let last=b.start,nodes=0
 assert.deepEqual([b.build.length,b.nodes,b.edges],[54,1350,1296])
 nat(last,1)
 for(const [idx,item] of b.build.entries()){
   const cell=graph.cases[idx]
   assert.deepEqual(item.slice(0,3),[cell.index,cell.graph,cell.nodes])
   assert.equal(item.length,7)
   nodes+=item[2]
   for(const t of item.slice(3)){nat(t,last);last=t}
 }
 assert.equal(nodes,1350)
 nat(b.upload,last);nat(b.sync,b.upload+1);nat(b.end,b.sync,start-1)
 return {total_ns:b.end-b.start,creation_ns:b.upload-b.start,upload_ns:b.end-b.upload,
           submission_ns:b.sync-b.upload,waiting_ns:b.end-b.sync}
}
function unfold(d){
 assert.deepEqual(d.columns,columns)
 assert.equal(d.vectors.length,end)
 const over={}
 let last=0,submissions=0,nodes=0
 const rows=d.vectors.map(v=>{
   assert.equal(v.length,columns.length)
   for(const n of [v[1],v[2],...v.slice(4)])nat(n)
   const r=Object.fromEntries(columns.map((k,i)=>[k,v[i]]))
   const [a,x,y,z,h,e,t,w,m]=v.slice(4,13)
   assert(last<a&&a<111e9&&a<x&&x<=y&&y<z&&z<=h&&h<e&&e<116e9)
   assert(h-x===w&&h-y===m&&w<1400e6&&valid(t))
   if(BigInt(t)>(1000n*BigInt(w)+2000000n)/999n)over[r.phase]=(over[r.phase]||0)+1
   last=e
   const len=base.includes(r.tag)?1:Number(r.tag.slice(1)),n=r.index?len:1
   const g=r.tag!==direct(r.tag),idx=g?1+r.index*6+lengths.indexOf(len):0
   const config=q.arms[keys[r.tag]]
   assert.deepEqual(v.slice(13),[n,g?1:n,idx,4177920,config.grid,config.nt])
   submissions+=r.submissions
   nodes+=n
   return r
 })
 const labels=q.layout.concat(q.balanced)
 const plain=rows.slice(first,draw),names=choose(plain)
 const [lo,selected,hi]=d.nomination
 assert.equal(d.nomination.length,3)
 assert.deepEqual(selected,names)
 nat(lo,rows[draw-1].checked_ns+1);nat(hi,lo,d.draws[0][0]-1)
 const pairs=names.flatMap(t=>comparisons(t).map(b=>[b,t]))
 assert.equal(d.draws.length,864)
 for(const [i,items] of previous.draws.entries())for(const [j,k] of items){
    const at=144*i+j
    assert.equal(d.draws[at].length,3)
    const [s,z,e]=d.draws[at]
    nat(z,0,1);nat(s,rows[draw+at-1].checked_ns+1);nat(e,s,rows[draw+at].include_start-1)
    labels.push(['draw',i+3,j,pairs[k][z]])
 }
 for(const h of q.order)h.tags.forEach((t,i)=>labels.push(['profiled',h.index,i,t]))
 assert.deepEqual(d.vectors.map(r=>r.slice(0,4)),labels)
 return {rows,names,plain,by_clock:{over,excess:sum(Object.values(over)),submissions,nodes}}
}
function activity(blocks,idx,cost){
 const rows=blocks.flat(),data={},paired={}
 for(const tag of panels[idx]){
   const r=rows.filter(v=>v.tag===tag)
   assert.equal(r.length,48)
   const compute_ns=clocks.map(f=>sum(r.map(v=>v[f])))
   data[tag]={compute_ns,issue_ns:sum(r.map(x=>x.submitted_ns-x.submit_ns)),
         checked_ns:sum(r.map(x=>x.checked_ns-x.include_start)),
         driver_calls:sum(r.map(x=>x.submissions)),nodes:sum(r.map(x=>x.launches)),
         ops:Number(48n*ops),tops:compute_ns.map(n=>Number(48n*ops)/(1000*n))}
 }
 for(const t of nominees[idx]){
    const a=data[t],b=data[direct(t)]
    assert.deepEqual([a.driver_calls,a.nodes,b.driver_calls],[48,b.nodes,b.nodes])
    const saving_ns=a.compute_ns.map((n,i)=>b.compute_ns[i]-n)
    paired[t]={direct:direct(t),saving_ns,host_issue_reduction_ns:b.issue_ns-a.issue_ns,
           observed_saving_ns:b.checked_ns-a.checked_ns,
           batches_to_offset_all_setup:saving_ns.map(n=>n>0?Number(BigInt(cost)/BigInt(n)+1n):null)}
 }
 return {tags:data,paired}
}
function comparison(raw){
 let hits=0
 for(const k of raw)hits+=k.wins
 const numerator=sign.tail(144,hits)
 const direction_ok=numerator*10800n<=(1n<<144n)
 const ret={raw,hits,upper_numerator:String(numerator),direction_ok,paired_inputs:[],speed_ratio:null,matched_TOPS:null,gate:false}
 if(raw.some(x=>x.n.includes(0)))return ret
 let D=1n
 for(const x of raw)for(const n of x.n)D*=BigInt(n)
 const values=[0,1].map(i=>raw.reduce((s,x)=>s+BigInt(x.ns[i])*(D/BigInt(x.n[i])),0n))
 const [a,b]=values
 for(const [j,x] of raw.entries()){
   const [u,v]=x.n
   if(v*x.ns[0]-u*x.ns[1]>=u*v*650000)ret.paired_inputs.push(j+3)
 }
 ret.speed_ratio=Number(a)/Number(b)
 ret.matched_TOPS=values.map(v=>Number(6n*D*ops)/Number(1000n*v))
 ret.gate=direction_ok&&100000n*a>102244n*b&&60n*D*ops>23117824n*b&&ret.paired_inputs.length>=5
 return ret
}
function ranking(d,sound,cost){
 const {names,plain,rows}=d,qualified=[],out=[]
 for(const [idx,t] of names.entries()){
   const rivals=comparisons(t)
   const blocks=range(6).map(i=>{
     const start=128*i+64*Number(i%2!==idx)
     return plain.slice(start,start+64)
   })
   const measures=activity(blocks,idx,cost)
   const balances=[],holdout={}
   let fixed=true,random=true,inputs=range(6).map(i=>i+3)
   for(const b of rivals)holdout[t+'_'+b]=Object.fromEntries(clocks.map(k=>[k,[]]))
   for(const [i,block] of blocks.entries()){
     const ring=range(8).map(j=>block[8*j].tag)
     const panel={}
     for(const k of clocks){
       const effect=fit.estimate(block.filter(v=>v.slot%8>=2).map(v=>v[k]))
       panel[k]={}
       for(const [j,b] of rivals.entries()){
          const id=t+'_'+b
          panel[k][id]=effect(ring.indexOf(b),ring.indexOf(t))
          const threshold_16ns=sum(block.filter(v=>v.tag===t||v.tag===b).map(v=>v[k]))
          const subset=previous.draws[i].filter(([pos,v])=>v===j+3*idx).map(([pos])=>rows[draw+144*i+pos])
          assert.equal(subset.length,24)
          const groups=[b,t].map(h=>subset.filter(v=>v.tag===h))
          const delta=subset.map(v=>(16*v[k]-threshold_16ns)*(v.tag===t?-1:1))
          holdout[id][k].push({threshold_16ns,n:groups.map(g=>g.length),ns:groups.map(g=>sum(g.map(v=>v[k]))),
             wins:delta.filter(u=>u>0).length,ties:delta.filter(u=>u===0).length})
       }
     }
     balances.push(panel)
   }
   for(const b of rivals)for(const [j,k] of clocks.entries()){
      const id=t+'_'+b
      const a=BigInt(measures.tags[b].compute_ns[j]),v=BigInt(measures.tags[t].compute_ns[j])
      if(100000n*a<=102244n*v||480n*ops<=23117824n*v)fixed=false
      const q=holdout[id][k]=comparison(holdout[id][k])
      if(!q.gate)random=false
      inputs=inputs.filter(i=>{
         const [u,x,y]=balances[i-3][k][id]
         return u>=650000&&x>0&&y>0&&q.paired_inputs.includes(i)
      })
   }
   const pass_gate=fixed&&random&&inputs.length>=5
   const qualifies=sound&&pass_gate
   if(qualifies)qualified.push(t)
   out.push({nomination:t,all_controls:{fixed,random,inputs,pass_gate},balances,holdout,measures,qualifies})
 }
 return {panels:out,qualified,continuous_result:null}
}
function counts(d){
 assert.deepEqual(d.metrics,previous.metrics)
 assert.equal(d.counts.length,12)
 const totals=Object.fromEntries(tags.map(t=>[t,[0,0,0,0,0]]))
 for(const [i,values] of d.counts.entries()){
   assert.equal(values.length,16)
   for(const [j,set] of values.entries()){
      assert.equal(set.length,5)
      const [E,A,T,R,W]=set
      assert(E>=A&&T===q.instructions&&W>=R)
      const total=totals[q.order[i].tags[j]]
      set.forEach((v,k)=>{nat(v,1);total[k]+=v;nat(total[k])})
   }
 }
 for(const [tag,v] of Object.entries(totals))assert.equal(v[2],(base.includes(tag)?24:12)*q.instructions)
 return totals
}
function check(d,kind){
 assert.equal(d.kind,kind)
 assert.equal(d.schema,137)
 const sha=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)
 assert(sha(d.review))
 if(kind==='synthetic')assert.equal(d.source,null)
 else assert(sha(d.source))
 assert.deepEqual(d.code,Object.fromEntries('ms137 base137 plan137 judge137 review137 measure137 session137'.split(' ').map(k=>[k+'.py',digest(read(0,k+'.py'))])))
 assert.equal(d.plan,old.id(q))
 const x=unfold(d),setup=build(d.setup,x.rows[0].include_start)
 const {consistent,enough_coverage,gap_ns}=d.observed
 nat(gap_ns,1)
 for(const z of [consistent,enough_coverage])assert.equal(typeof z,'boolean')
 const timing_usable=consistent&&enough_coverage&&gap_ns<=1e9&&x.by_clock.excess===0
 const results=ranking(x,timing_usable,setup.total_ns)
 const derived={timing_usable,results,by_clock:x.by_clock,setup,range_count:192,hardware_tensor:192*q.instructions,
        words:q.words*end,totals:counts(d),duration_result:null,independent_randomness_verified:false}
 near(derived,d.computed)
 return results.qualified
}
if(require.main===module){
 const [file]=process.argv.slice(2)
 assert.equal(process.argv.length,3)
 if(file==='--verify')console.log(old.id(q))
 else{
   const pipe=file==='--pipe'
   const data=JSON.parse(fs.readFileSync(pipe?0:file,'utf8'))
   console.log(pipe?'Synthetic':'Timing review',check(data,pipe?'synthetic':'local review'),'no duration result')
 }
}
module.exports={check,unfold,build,counts}
