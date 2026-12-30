'use strict'
// Check segment costs by streaming ranks, integer shortest paths and suffix partitions. Checking local files only.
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
Object.assign(pins,{
 'r104/design104.json':'3871948e565fbed1bd629dedcb224f2af42f49c7a964619c08bff0a03a6a3161',
 'r104/prefix104.json':'83803826f8918886be83bb982f788e88375dcb095a968369622977cdbeb664c6'
})
const total=65536/16,step=16*16*4*510,last=356515840,ops=step*total*W
const choices=[16,24,31,32,64],delays=[0,10000,25000,50000,75000,100000]
const add=a=>a.reduce((x,y)=>x+y,0)
const digest=v=>crypto.createHash('sha256').update(JSON.stringify(v)).digest('hex')
const range=(n,start=0)=>Array.from({length:n},(_,i)=>i+start)
const sets=range(682,1)
const gcd=(a,b)=>b?gcd(b,a%b):Math.abs(a)
const pair=(a,b)=>[a/gcd(a,b),b/gcd(a,b)]
function sequence(n){
  let t=0,acc=0
  return range(n).map(()=>{
    t+=total
    const q=Math.floor(t/n)
    t-=q*n;acc+=q;return q
  })
}
function budget(recipe,cost){
  const s=add(recipe.map(k=>cost[k]))
  return pair(ops-H*s,H*(recipe.length-1))
}
function grid(t){
  let q=0,now=0,initial,firstEnd,rank=step
  const a=[[0,0]]
  for(const [dt,n] of t){
    A(Number.isSafeInteger(dt)&&dt>0&&Number.isSafeInteger(n)&&n>=0)
    if(!q&&n){initial=now;firstEnd=now+dt}
    q+=n
    while(rank<=q){
      a.push([Math.max(0,now-firstEnd),now+dt-initial])
      rank=rank===last?last+1:Math.min(last,rank+step)
    }
    now+=dt
  }
  A.equal(q,last);A.equal(a.length,684)
  return a
}
const bounds=r=>r[0].map((_,j)=>[Math.min(...r.map(q=>q[j][0])),Math.max(...r.map(q=>q[j][1]))])
function optimal(record,prices,sizes){
  // Take the reported rational as a candidate. Verify all path inequalities,
  // exact equality at the sink, the number of ties, and every recipe.
  const [f,b]=record.fee
  A(Number.isSafeInteger(f)&&Number.isSafeInteger(b)&&gcd(f,b)===1&&f>=0&&b>0)
  const val=Array(total+1).fill(null),ways=Array(total+1).fill(0n)
  val[0]=0;ways[0]=1n
  for(let i=0;i<total;i++)if(val[i]!==null){
    for(const j of sizes){
      const k=i+j
      if(k>total)break
      const t=val[i]+prices[j]*b+f
      A(Number.isSafeInteger(t))
      if(val[k]===null||val[k]>t){val[k]=t;ways[k]=ways[i]}
      else if(val[k]===t)ways[k]+=ways[i]
    }
  }
  A.equal(digest(val),record.potential)
  A.equal(BigInt(val[total]-f)*BigInt(H),BigInt(ops)*BigInt(b))
  A.equal(String(ways[total]),record.ways)
  const perms=n=>n<=1?1n:BigInt(n)*perms(n-1)
  const recipes=record.recipes.map(r=>r.flatMap(([x,n])=>Array(n).fill(x)))
  A.equal(new Set(recipes.map(z=>z.join(','))).size,recipes.length)
  let count=0n
  for(const [i,z] of recipes.entries()){
    A.equal(add(z),total)
    A(z.every((k,j)=>sizes.includes(k)&&(!j||z[j-1]<=k)))
    A.deepEqual(budget(z,prices),record.fee)
    const runs=Array.from(new Set(z),t=>[t,z.filter(x=>x===t).length])
    A.deepEqual(runs,record.recipes[i])
    count+=runs.reduce((q,[k,m])=>q/perms(m),perms(z.length))
  }
  A.equal(count,ways[total]);A.deepEqual(recipes.map(z=>add(z.map(k=>prices[k]))),record.ns)
  return recipes
}
function suffix(n,values){
  const cuts=sequence(n)
  const dp=range(n+1).map(()=>new Map())
  dp[n].set('0,0',[0,0,0,0,1n])
  for(let i=n-1;i>=0;i--){
    let m=0
    for(let j=i;j<n;j++){
      m+=cuts[j]
      const miss=Math.max(0,m*step-last)
      const [l,h]=values[miss?683:m]
      for(const [k,u,a,b,count] of dp[j+1].values()){
        const key=[k+1,miss+u].join(','),hit=dp[i].get(key)
        if(hit){
          hit[2]=Math.min(hit[2],l+a);hit[3]=Math.max(hit[3],h+b);hit[4]+=count
        }else dp[i].set(key,[k+1,u+miss,l+a,h+b,count])
      }
    }
  }
  const rows=Array.from(dp[0].values()).sort((a,b)=>a[0]-b[0]||a[1]-b[1])
  const same=rows.filter(t=>!t[1])
  const masks=r=>r.reduce((m,t)=>m+t[4],0n)
  A.equal(masks(rows),1n<<BigInt(n-1))
  const tests=delays.map(v=>{
    const spare=a=>BigInt(ops-H*(a+v*(n-1)))
    const any=same.find(t=>spare(t[2])>0n)?.[0]??null
    const final=same.find(t=>same.filter(u=>u[0]>=t[0]).every(u=>spare(u[3])>=0n))?.[0]??null
    const cap=[2300,2375,3352].map(r=>rows.find(([k,u,l])=>spare(l)*BigInt(1000*r)>BigInt(u)*BigInt(W*H))?.[0]??null)
    return [v,any,final,...cap]
  })
  let best=null
  for(const [k,u,a] of rows)if(u&&k<(tests[0][1]??n+1)&&ops>H*a){
    const x=BigInt(u)*BigInt(W*H),y=BigInt(ops-H*a)
    if(!best||best[0]*y>x*best[1])best=[x,y,k,u,a]
  }
  const [x,y,k,u,a]=best
  return {masks:String(masks(rows)),within:String(masks(same)),intervals:same.map(([k,u,a,b,num])=>[k,a,b,String(num)]),
    tests,tail:[k,u,a,Number(x/y)],cases:rows.length,states:digest(rows.map(([k,u,a,b,num])=>[k,u,a,b,String(num)]))}
}
function verify(d,folder){
  A(d.gpu_run===false&&d.observed_tops===null&&d.ops===ops&&d.groups===total&&d.instruction_step===step&&
    d.words===510*64*128&&d.ops_per_ns===H&&d.checked===122&&d.instruction_limit===last)
  A.deepEqual(d.source,Object.fromEntries(['design104.json','prefix104.json'].map(k=>[k,pins['r104/'+k]])))
  A.deepEqual(d.tail_assumptions,[2300,2375,3352])
  const primary=get(folder,'r55/fp4_bins.json.gz'),side=get(folder,'r57/fp4.json.gz')
  const design=get(folder,'r104/design104.json'),ref=get(folder,'r104/prefix104.json')
  A.equal(primary.length,3)
  A.deepEqual(primary,side.count.map(t=>t[0].map(([a,b,c,q])=>[a,q])))
  const table=primary.map(grid)
  A.equal(digest(table),d.grid)
  const values=bounds(table),price=values.map(v=>v[1])
  const known=new Set()
  for(const n of choices){
    const piece=design.segments['c'+n],z=sequence(n)
    A.deepEqual(z.map(k=>k*step),piece.tensor)
    A.deepEqual(z.map(k=>k*16),piece.iterations)
    A.equal(piece.extra_result_bytes,(n-1)*d.words*8)
    z.forEach(t=>known.add(t))
    A.deepEqual(d.cuts[n],suffix(n,values))
  }
  A.deepEqual(Object.keys(d.cuts),choices.map(String))
  A.deepEqual([...known].sort((a,b)=>a-b),d.old_steps)
  let winner=null
  for(const n of range(122,7)){
    const recipe=sequence(n),r=ref.projected[n-7]
    A.equal(n,r.n)
    const mix=data=>[0,1].map(k=>add(recipe.map(t=>data[t][k])))
    A.deepEqual(r.combined_ns,mix(values));A.deepEqual(r.segments_ns,table.map(mix))
    const [u,v]=budget(recipe,price)
    A.deepEqual(r.spare_ns_per_boundary,[u,v])
    if(!winner||BigInt(u)*BigInt(winner.fee[1])>BigInt(winner.fee[0])*BigInt(v))
      winner={count:n,fee:[u,v],ns:mix(values)[1]}
  }
  A.deepEqual(winner,d.base)
  optimal(d.old,price,d.old_steps);optimal(d.optimal,price,sets)
  A.equal(d.omissions.length,3)
  for(const [i,a] of d.omissions.entries()){
    A.equal(i,a.omitted)
    const filtered=bounds(table.filter((_,k)=>i!==k))
    const recipes=optimal(a.trained,filtered.map(v=>v[1]),sets)
    A.deepEqual(recipes.map(r=>budget(r,table[i].map(t=>t[1]))),a.other)
  }
}
if(require.main===module){
  A.equal(process.argv.length,3)
  const d=JSON.parse(fs.readFileSync(path.join(__dirname,'restart_margin.json')))
  verify(d,process.argv[2])
  console.log('CPU only. Checked 122 schedules, all restart masks, one full and four restricted price proofs.')
}
module.exports={verify,suffix}
