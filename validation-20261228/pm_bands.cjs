'use strict'
// A forward interval sweep with integer coordinates. Checking local files only.
const A=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs')
const zlib=require('node:zlib'),crypto=require('node:crypto')
const H=3352000,W=32768
const pins={
 'r55/fp4_bins.json.gz':'2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6',
 'r57/fp4.json.gz':'9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b',
 'r102/alignment102.json':'78cfc65e2f53368a505307d5430555a38fb9ac35f4dabbe07a8cb689ea95d4cc'
}
function get(dir,key){
 const buf=fs.readFileSync(path.join(dir,key))
 A.equal(crypto.createHash('sha256').update(buf).digest('hex'),pins[key])
 return JSON.parse(key.endsWith('.gz')?zlib.gunzipSync(buf):buf)
}
function coalesce(set){
 // Walk by decreasing upper bound, and retain disjoint components.
 const pieces=[]
 for(const pair of set.slice().sort((a,b)=>b[1]-a[1])){
   if(!pieces.length||pieces.at(-1)[0]>pair[1]) pieces.push(pair.slice())
   else pieces.at(-1)[0]=Math.min(pieces.at(-1)[0],pair[0])
 }
 return pieces.reverse()
}
function locate(grid){
 const data=[]
 let t=0
 grid.forEach(([dt,n],ix)=>{
  A(Number.isInteger(dt)&&dt>0&&Number.isInteger(n)&&n>=0)
  if(n)data.push({i:ix,s:t,e:t+dt,n})
  t+=dt
 })
 A(data.length)
 return {data,t}
}
function duration(grid,free,outer,w=W,h=H){
 const {data,t}=locate(grid)
 // A left endpoint is a change of available work. Keep the greatest work
 // attainable from all bin pairs with exactly this endpoint.
 const at=new Map()
 for(let j=0;j<data.length;j++){
   let n=0
   for(let i=j;i>=0;i--){
      n+=data[i].n
      if(!free&&i!==0)continue
      const left=Math.max(0,outer?data[j].s-data[i].e:data[j].e-data[i].s)*h
      at.set(left,Math.max(at.get(left)??0,n))
   }
 }
 const growth=[]
 let top=-1
 for(const key of Array.from(at.keys()).sort((a,b)=>a-b)){
    const n=at.get(key)
    if(n<=top)continue
    top=n
    const end=Math.min(t*h,n*w)
    if(end>key||(!outer&&end===key))growth.push([key,end])
 }
 return coalesce(growth)
}
function ask(grid,d,w=W,h=H){
 const {data}=locate(grid),origin=data[0],k=Math.ceil(d*h/w)
 let first=null,sliding_min=null
 const start_bins=[],begin=[0,0]
 let free_max=0
 // The start moves forward. Each start keeps a maximal
 // count compatible with d and locates the earliest k-th event.
 let j=0,total=0,stop=0,available=0
 for(let i=0;i<data.length;i++){
   const x=data[i]
   if(x.e<=origin.s+d)begin[0]+=x.n
   if(x.s<origin.e+d)begin[1]+=x.n
   while(stop<data.length&&data[stop].s<x.e+d) available+=data[stop++].n
   if(available>=k)start_bins.push(x.i)
   free_max=Math.max(free_max,available)
   available-=x.n
   while(j<data.length&&total<k)total+=data[j++].n
   if(total>=k){
      const y=data[j-1],lo=Math.max(0,y.s-x.e)
      if(!i)first=[x.i,y.i,lo,y.e-x.s,total-y.n,total]
      if(sliding_min===null||sliding_min>lo)sliding_min=lo
   }
   total-=x.n
 }
 return {d,k,first,begin,free_max,sliding_min,start_bins}
}
function edgeCheck(grid,q){
 const {data}=locate(grid)
 const feasible=[]
 for(let first=0;first<data.length;first++){
   let count=0
   for(let last=first;last<data.length;last++){
     if(data[last].s>=data[first].e+q.d)break
     count+=data[last].n
     if(count>=q.k)feasible.push([first,last,count])
   }
 }
 A.equal(feasible.length,1)
 const [start,end,n]=feasible[0],left=data[start],right=data[end]
 const inner=n-left.n-right.n,early=right.s-q.d,late=left.e
 return {bins:[left.i,right.i],boundaries:[left.s,left.e,right.s,right.e],edge_counts:[left.n,right.n],
   inner,start_open:[early,late],certainly_outside:[early-left.s,right.e-(late+q.d)],
   inside_ns:late-early,inside_at_least:q.k-inner,outside_ns:right.e-left.s-q.d,outside_at_most:n-q.k}
}
function build(dir){
 const [trace,paired,earlier]=Object.keys(pins).map(key=>get(dir,key))
 A.equal(trace.length,3)
 A.equal(paired.count.length,3)
 const records=paired.count.map(([periods],i)=>{
    const grid=periods.map(([ns,elapsed,active,total])=>[ns,total])
    A.deepEqual(grid,trace[i])
    A.equal(grid.reduce((v,r)=>v+r[1],0),356515840)
    const queries=[900000,1000000,1001000].map(d=>ask(grid,d))
    A.equal(queries[1].free_max,earlier.rows[i].at_ms.count)
    return {queries,first_certain:duration(grid,false,false),first_outer:duration(grid,false,true),
      free_certain:duration(grid,true,false),free_outer:duration(grid,true,true),
      twice_slack:[queries[0].d-queries[0].first[3],queries[1].first[2]-queries[1].d]}
 })
 const possible_outer=coalesce(records.flatMap(v=>v.free_outer))
 const right=possible_outer.findIndex(q=>q[0]>=1e6*H)
 A(right>0)
 const a=possible_outer[right-1][1],b=possible_outer[right][0]
 const gap=[a,b,Math.floor(a/H)+1,Math.floor(b/H)]
 A.deepEqual(gap.slice(2),[1000158,1008628])
 return {version:1,ref:'e8274861df1164f0cb7d6b137f9a363c33bb49e2',hashes:pins,operations:[H,W],
  device:false,qualified:null,records,possible_outer,gap,edge:edgeCheck(trace[1],records[1].queries[1])}
}
function verify(d,dir){
 const source=build(dir)
 A.deepEqual(d,source)
 const e=d.edge
 const inWork=BigInt(e.inside_at_least),outWork=BigInt(e.outside_at_most)
 const cross=inWork*BigInt(e.outside_ns),unit=outWork*BigInt(e.inside_ns)
 A(cross>639n*unit&&cross<640n*unit)
 A.equal(e.certainly_outside.reduce((p,q)=>p+q),17257)
 A.equal(d.gap[3]-d.gap[2]+1,8471)
 return {ns:d.gap.slice(2),exterior:e.outside_at_most,any_start:d.records.map(t=>t.queries[1].start_bins)}
}
if(require.main===module)console.log(verify(JSON.parse(fs.readFileSync(path.join(__dirname,'pm_bands.json'))),process.argv[2]))
module.exports={duration,ask,build,verify}
