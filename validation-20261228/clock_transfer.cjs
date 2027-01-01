'use strict'
// Independent schedule and counter association. Rates use integer clocks doubled
// so that the arithmetic mean of two side durations has no rounding ambiguity.
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs')
const z=require('node:zlib'),crypto=require('node:crypto')
const home=fs.existsSync(path.join(__dirname,'capacity_ranges.cjs'))?__dirname:path.join(__dirname,'../public')
const c=require(path.join(home,'capacity_ranges.cjs'))
const captures={'71':'287f117a0387f84a983e52d8f1ce74b092722f57f6e125f8ef6731ed3e0e42dc',
                '78':'0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'}
const work=510n*128n*64n*65536n*128n*2n
const costs=[0,10000,20000,25000,30000,50000,70000,100000]
const tags=['q0','c8x64','p16t0321u32','xv32O3']
const order=['0123','0132','0213','0231','0312','0321']
const mode=['','E','EAT','EATRW','EATRB','EATRI']
const columns={E:'sm__cycles_elapsed',A:'sm__cycles_active',T:'sm__inst_executed_pipe_tensor',
  R:'smsp__warps_eligible',W:'smsp__warps_active',B:'smsp__warps_issue_stalled_barrier',I:'sm__issue_active'}
function load(folder){
 const buf=fs.readFileSync(path.join(folder,'r71/capture71.json.gz'))
 a.equal(crypto.createHash('sha256').update(buf).digest('hex'),captures[71])
 return [JSON.parse(z.gunzipSync(buf)),c.load(path.join(folder,'r78'))]
}
function readings(doc,n){
 if(n===71){
   a.equal(doc.plan,'eec52e135fb663fd174217ea3d12b3acbca7a77b70f2473b0ad1665407951733')
   a.equal(doc.complete,true);a.equal(doc.seen,true)
   a.equal(doc.rows.length,1740);a.equal(doc.groups.length,36)
 }else{
   a.equal(n,78)
   c.replay(doc)
 }
 let last=0
 const out=[],off=[]
 for(const [j,row]of doc.rows.entries()){
   const {include_start:i,begin_ns:b,end_ns:e,checked_ns:f,event_ns:t}=row
   for(const v of [i,b,e,f,t])a(Number.isSafeInteger(v)&&v>0)
   a(i>last&&i<=b&&b<e&&e<f&&t<1200e6)
   a.equal(row.wall_ns,e-b);last=f
   a.equal(row.boundaries,true);a.equal(row.errors,0);a.equal(row.words,4177920)
   if(j<12||(j-12)%48<16||(j-12)%48>=32)continue
   const slot=(j-12)%16,g=Math.floor((j-12)/48),block=doc.groups[g]
   const trio=[doc.rows[j-16],row,doc.rows[j+16]]
   if(n===71){
      const index=Math.floor(g/6)
      const key=mode[(index+[0,1,5,2,4,3][g%6])%6]
      const k=(slot%4+Math.floor(slot/4))%4
      a.equal(row.tag,tags[Number(order[index][k])]);a.equal(row.index,index+3)
      if(!key)a.equal(block,null)
      else{
         a.deepEqual(block.metrics,[...key].map(t=>columns[t]+'.sum'))
         a.equal(block.manual,true);a.equal(block.dropped,0);a.equal(block.passes,1)
         for(const v of [block.raw,block.planned,block.event_ns])a.equal(v.length,16)
      }
   }
   for(const [i,r]of trio.entries()){
     a.deepEqual([r.index,r.tag,r.slot,r.phase],[row.index,row.tag,slot,block&&i===1?'profiled':'plain'])
   }
   if(!block){if(row.tag==='half')off.push(trio);continue}
   const label='x'+String(slot).padStart(2,'0')+'_'+row.tag+'_'+row.index+'_'+slot
   a.equal(block.planned[slot],label)
   a.equal(block.event_ns[slot],t)
   const v=block.raw.filter(x=>x.name===label)
   a.equal(v.length,1)
   const nums=v[0].counters
   a.equal(nums.length,block.metrics.length)
   for(const [l,value]of nums.entries()){
     a(Number.isFinite(value)&&value>=0)
     a(Number.isSafeInteger(value)||(block.metrics[l]==='sm__issue_active.sum'&&Number.isSafeInteger(2*value)))
   }
   const [E,A,T]=nums
   a(E>0)
   if(A!==undefined){a(A>0&&A<=E);a.equal(BigInt(T)*32768n,work)}
   out.push({n,label:n+'-'+row.tag,tag:row.tag,trio,E,A})
 }
 return {out,off}
}
function distribution(groups,k,profiled){
 a.equal(groups.length,96)
 const patterns=Array(8).fill(0)
 let agree=0,opposite=0
 for(const trio of groups){
   const [x,y,z]=trio.map((v,i)=>{
     const limit=i===1&&profiled?35e6:33e6
     a.notEqual(v[k],limit)
     return Number(v[k]>limit)
   })
   patterns[x*4+y*2+z]++
   if(x===z){agree++;if(y!==x)opposite++}
 }
 return {patterns,agree,opposite}
}
const cmp=(x,y)=>Number(x.e*y.d-y.e*x.d)
function index(group,k){
 const workRows=group.filter(x=>x.A!==undefined).sort((x,y)=>x.A-y.A)
 const first=BigInt(workRows[0].A)
 const labels=v=>Array.from(new Set(v.map(x=>x.label))).sort()
 const factors=group.map(({tag,label,E,trio})=>{
   const [x,y,z]=trio.map(v=>v[k])
   const short=Math.min(x,z),long=Math.max(x,z)
   const mismatch=tag==='half'&&y>35e6&&short<33e6
   let t=short
   if(tag==='half'){
     if(y>35e6&&short<33e6)t=long>33e6?long:y
     if(y<35e6&&short>33e6)t=y
   }
   return {label,e:BigInt(E),mismatch,center:y*2,mean:x+z,near:short*2,both:long*2,compatible:2*Math.min(y,t)}
 })
 const result={}
 let ref
 for(const key of ['center','mean','near','both','compatible']){
   const bank=factors.map(v=>({...v,d:BigInt(v[key])})).sort(cmp)
   const high=bank.at(-1)
   if(!ref)ref=high
   const extra=bank.filter(t=>cmp(t,ref)>0)
   const product=2n*work*high.e,den=first*high.d
   const can=p=>product*(1000000n+p)>=3352000n*den*(1000000n-p)
   let l=-1n,r=1000000n
   while(r-l>1n){
     const m=(l+r)/2n
     if(can(m))r=m;else l=m
   }
   // Walk the frontier once in increasing E/d order for each tolerance.
   function eligible(ppm){
      const p=BigInt(ppm)
      let stop=0,total=0
      for(const v of bank){
         const left=work*2n*v.e*(1000000n+p),unit=3352000n*v.d*(1000000n-p)
         while(stop<workRows.length&&left>=unit*BigInt(workRows[stop].A))stop++
         total+=stop
      }
      return total
   }
   result[key]={floor_milli_TOPS:Number(product/den),upper_milli_TOPS:Number((product+den-1n)/den),
        first_possible_ppm:Number(r),supplying:labels(bank.filter(v=>cmp(v,high)===0)),
        work:labels(workRows.filter(v=>BigInt(v.A)===first)),over_center:extra.length,
        over_slow_to_fast:extra.filter(v=>v.mismatch).length,pairs:workRows.length*bank.length,possible:costs.map(eligible)}
 }
 return result
}
function contrast(rows,tolerance_ppm){
 const cells=new Map()
 for(const [j,item] of rows.entries()){
   if(!item.A)continue
   const key=Math.floor(j/16)+'/'+item.label
   if(!cells.has(key))cells.set(key,[])
   cells.get(key).push(item)
 }
 const summary={tolerance_ppm}
 for(const label of ['r71','all','half','rest'])summary[label]=[0,0,0,0,0]
 for(const bin of cells.values()){
   a.equal(bin.length,4)
   a.equal(new Set(bin.map(v=>v.trio[1].index)).size,1)
   const key=bin[0].n===71?'r71':bin[0].tag==='half'?'half':'rest'
   const p=BigInt(tolerance_ppm)
   for(let i=0;i<4;i++)for(let h=1;h<4;h++){
      const x=bin[i],y=bin[(i+h)%4]
      const aLow=BigInt(x.A-y.A)*1000000n>p*BigInt(x.A)
      const eHigh=BigInt(y.E-x.E)*1000000n>p*BigInt(x.E)
      for(const group of ['all',key]){
         const o=summary[group]
         o[0]++
         if(aLow)o[1]++
         if(eHigh)o[2]++
         if(aLow||eHigh)o[3]++
         if(aLow&&eHigh)o[4]++
      }
   }
 }
 a.equal(summary.all[0],2304)
 return summary
}
function compute(x,y){
 const {out:r}=readings(x,71),{out:s,off}=readings(y,78)
 const all=r.concat(s),common=all.filter(v=>v.A!==undefined).length
 a.equal(common,768);a.equal(all.length,864)
 const clocks={}
 for(const k of ['wall_ns','event_ns']){
   const h=s.filter(t=>t.tag==='half')
   clocks[k]={on:distribution(h.map(v=>v.trio),k,true),off:distribution(off,k,false),
      pooled:index(all,k),R71:index(r,k),R78:index(s,k),same_image_78:index(s.filter(v=>v.tag!=='q0'),k),
      q0:index(all.filter(t=>t.tag==='q0'),k),level_only:index(s.filter(v=>v.tag==='level'),k),half_only:index(h,k)}
   clocks[k].repeat={}
   for(const key of ['near','compatible'])clocks[k].repeat[key]=contrast(all,clocks[k].pooled[key].first_possible_ppm)
 }
 return {schema:'clock-transfer-1',captures,tolerance_ppm:costs,ordinary_analogs:2*all.length,
   elapsed:all.length,common,goal:3352,clocks,gpu_result:null}
}
if(require.main===module){
 const result=compute(...load(process.argv[2]))
 a.deepEqual(result,JSON.parse(fs.readFileSync(path.join(__dirname,'clock_transfer.json'))))
 console.log('Counter-to-time sensitivity, no performance credit',result.common,result.elapsed)
}
module.exports={load,readings,compute,index}
