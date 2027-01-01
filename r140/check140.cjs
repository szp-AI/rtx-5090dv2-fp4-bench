'use strict'
// Independently reconstruct every requested poll and power reading, using relative nanoseconds.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const ok=require('node:assert/strict')
const home=path.dirname(__dirname),root=fs.existsSync(path.join(home,'r137'))?home:path.join(home,'release')
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')
const expected={"61":"1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542","64":"72ef3dd81c6180e9549dca62c6369bfb0e586dfc76b16a21dd08ab5a9a5a7f98","134":"a1dadd09fc6b9325080cbb1798a5b07d428053fb208ff1af476e1174caf74fcf","137":"87f5ba6fa1d23758289d90a5acde214abc1eb480adc5095e2fe52b2392cd5e6c"}
for(const [k,h] of Object.entries(expected)){
 const dir=path.join(root,'r'+k),buf=fs.readFileSync(path.join(dir,'SHA256SUMS'))
 ok.equal(sha(buf),h)
 for(const row of buf.toString('ascii').trimEnd().split(/\r?\n/)){
   const [hash,file]=row.split('  ')
   ok.equal(path.basename(file),file)
   ok.equal(sha(fs.readFileSync(path.join(dir,file))),hash)
 }
}
const {compare}=require(path.join(root,'r64/power_interval.cjs'))
const prior=require(path.join(root,'r134/check134.cjs'))
const g=require(path.join(root,'r137/check137.cjs'))
const {valid,screens}=require(path.join(root,'r137/clock137.cjs'))
const W='W limit enforced C util clock flags'.split(' '),extra=['external','compute','new_mixed']
const poll='start_ns e0_ns e1_ns sample_ns delta_mJ'.split(' ').concat(W,extra,['retry_bad'])
const retry='census0_ns census1_ns power0_ns power1_ns'.split(' ').concat(W,extra)
const spec=new Map([[106,[30,30,1854]],['trial',[24,0,2232]],[113,[24,24,1080]],[137,[42,42,1866]],
 [96,[24,0,2520]],[83,[72,0,1512]],['matched',[72,0,2664]],['drawn',[72,0,2664]]])
const nat=(n,l=0,h=Number.MAX_SAFE_INTEGER)=>ok(Number.isSafeInteger(n)&&n>=l&&n<=h)
const arr=(v,n)=>ok(Array.isArray(v)&&v.length===n)
const keys=(o,list)=>ok.deepEqual(Object.keys(o).sort(),list.split(' ').sort())
function phase(k,j){
 const n=spec.get(k)[0]
 if(j<n)return j<n/3?'layout':'warm'
 if(typeof k==='string'&&k!=='trial')return k
 if(k===83)return j<1224?'plain':'profiled'
 if(k===96||k==='trial'){
   const width=k===96?400:352
   if(j>=24+6*width)return 'profiled'
   return (j-24)%width<64?'plain':'draw'
 }
 if(k===113)return j<408?'plain':j<984?'draw':'profiled'
 return j<n+768?'plain':j<n+1632?'draw':'profiled'
}
function sensor(v,i,fields){
 arr(v,fields.length)
 const r=Object.fromEntries(fields.map((t,j)=>[t,v[j]]))
 for(const [k,x] of Object.entries(r)){
   ok(typeof x==='number'&&Number.isFinite(x)&&x>=0)
   if(!['external','compute'].includes(k))nat(x)
 }
 nat(r.W,1,1999999);r.W/=1000
 ok(r.limit===400&&r.enforced===400&&r.C<63&&r.util<=100&&r.clock<100000&&!(r.flags&232))
 ok(r.compute<=r.external&&r.external<35&&r.compute<.5)
 if(i<12)ok(r.C<60&&r.W<170&&r.util<25)
 if(fields===retry)ok(r.census0_ns<=r.census1_ns&&r.census1_ns<=r.power0_ns&&r.power0_ns<=r.power1_ns)
 return r
}
function series(d){
 const z=d.polls.map((v,i)=>sensor(v,i,poll)),n=z.length
 ok(n>=15&&n<=15+2*d.rows.length&&z[0].start_ns>0&&z[0].delta_mJ===0)
 ok(z[11].start_ns>=11900000000&&z[n-1].sample_ns<d.end)
 ok(z[12].sample_ns<d.rows[0][0]&&d.rows.at(-1)[3]<z[n-2].start_ns)
 let seen=0
 for(const [i,v] of z.entries()){
   ok(v.start_ns<=v.e0_ns&&v.e0_ns<=v.e1_ns&&v.e1_ns<=v.sample_ns)
   if(i){
     ok(v.start_ns>z[i-1].sample_ns&&v.delta_mJ>=z[i-1].delta_mJ)
     if(i<12)ok(v.start_ns-z[i-1].sample_ns>=990000000)
   }
   if(i>=4)ok(z.slice(i-4,i+1).some(t=>t.external<15))
   if(!v.retry_bad)continue
   const item=d.retries[seen++];arr(item,5)
   const [idx,delay,count,a,b]=item
   ok(idx===i&&i>0&&count===v.retry_bad);nat(delay,88000000,349999999)
   const x=sensor(a,i,retry),y=sensor(b,i,retry)
   ok(x.census0_ns===v.start_ns&&x.power1_ns+delay<=y.census0_ns)
   ok(y.census1_ns<=v.e0_ns&&v.e1_ns<=y.power0_ns&&y.power1_ns<=v.sample_ns)
   for(const k of W)ok.equal(y[k],v[k])
   for(const k of extra)ok.equal(Math.max(x[k],y[k]),v[k])
 }
 arr(d.retries,seen)
 return z
}
function meter(d,setup){
 keys(d,'stage rows polls checkpoints retries end')
 const k=d.stage,[offset,anchor,length]=spec.get(k)
 nat(d.end,11900000001,119999999999)
 arr(d.rows,length)
 let event_excess=0,previous=11900000000,maximum_ns=0
 const active={}
 for(const [j,v] of d.rows.entries()){
   arr(v,5)
   const [a,b,h,e,t]=v
   for(const n of v)nat(n,1,119999999999)
   ok(previous<a&&a<111e9&&a<b&&b<h&&h<e&&(k==='trial'||e<116e9)&&h-b<1400e6&&valid(t))
   previous=e
   if(999*t>1000*(h-b)+2000000)event_excess++
   maximum_ns=Math.max(maximum_ns,h-b)
   active[phase(k,j)]=0
 }
 const z=series(d)
 ok.equal(setup!=null,k===137)
 if(k===137){
   nat(setup.start,z[11].sample_ns+1)
   nat(setup.upload,setup.start+1)
   nat(setup.sync,setup.upload+1)
   nat(setup.end,setup.sync,z[12].start_ns-1)
 }
 arr(d.checkpoints,15+2*length)
 let last=0,stamp=0,cursor=0
 for(const [j,cp] of d.checkpoints.entries()){
    arr(cp,2)
    const [a,idx]=cp
    nat(a,Math.max(1,last),119999999999)
    const forced=j<13||j>=13+2*length,due=forced||a-stamp>=205000000
    ok.equal(idx,due?cursor:-1)
    last=a
    if(due){
      const s=z[cursor++]
      ok.equal(s.start_ns,a);last=s.sample_ns;stamp=a
    }
    if(!forced){
      const row=Math.floor((j-13)/2),v=d.rows[row],m=(j-13)%2*2
      ok(v[m]<=a&&last<=v[m+1])
      if(due)active[phase(k,row)]++
    }
 }
 ok.equal(cursor,z.length)
 for(let j=offset;j<length;j++)ok(active[phase(k,j)]>0)
 let gap_ns=0
 for(let j=13;j<z.length-1;j++)gap_ns=Math.max(gap_ns,z[j].e1_ns-z[j-1].e0_ns)
 ok(gap_ns>=maximum_ns)
 const electrical=compare(z,d.rows[anchor][0],d.rows.at(-1)[3])
 const usable=gap_ns<=1e9&&event_excess===0&&electrical.consistent===true&&electrical.enough_coverage===true
 return {active,event_excess,polls:z.length,gap_ns,maximum_ns,electrical,usable}
}
function check(bundle,kind){
 keys(bundle,'version source family origin legacy meters duration')
 ok.equal(bundle.version,140)
 ok.equal(bundle.duration,null)
 ok.equal(bundle.origin,kind)
 const files=['base140.py','meter140.py','view140.py','check140.cjs']
 // Permit exactly the unmodified predecessor or this release. Never mix the two.
 const priorSource={"base140.py":"05f7b1df6d24c7c9c7f4af12d67693faa897c0f33913e4086ae0c744dd70d471","check140.cjs":"3855a663ca84c5571daad7c73d25ceb531d49b39ceb7a47c811f8ed0e64b5e79","meter140.py":"aff16dee5e0dca8ddbb7232e4d5f16210594d76ecafad11f8895a4a7190b6146","view140.py":"3b9afe1c6b85c06b2f8d02b058b9bd6a6955078f761d4e4a7d288e9ef0c70de2"}
 const here=Object.fromEntries(files.map(f=>[f,sha(fs.readFileSync(path.join(__dirname,f)))]))
 ok.deepEqual(bundle.source,bundle.source['meter140.py']===priorSource['meter140.py']?priorSource:here)
 const d=bundle.legacy,group=bundle.family,tests=bundle.meters
 let old
 if(group===137){
   arr(tests,1)
 }else if(group===134){
   prior.check(d);screens(d)
   old=d.records.filter(r=>[106,'trial',113].includes(r.stage))
   arr(tests,old.length)
 }else{
   ok.equal(group,139)
   ok([1,2,3,4].includes(tests.length))
   arr(d,tests.length)
 }
 return tests.map(({observation:x,summary:s},j)=>{
    keys(tests[j],'observation summary')
    const out=meter(x,group===137?d.setup:null)
    ok.deepEqual(out,s)
    if(group===137){
       ok.equal(x.stage,137)
       ok.deepEqual(x.rows,d.vectors.map(v=>[v[4],v[5],v[8],v[9],v[10]]))
       ok.deepEqual(d.observed,{gap_ns:s.gap_ns,consistent:s.electrical.consistent,enough_coverage:s.electrical.enough_coverage})
       // The older graph replay expects a Boolean. Only bridge a genuine
       // three-state observation after checking the original against all polls.
       const empty=s.electrical.consistent===null
       if(empty){
         ok.equal(s.electrical.enough_coverage,false)
         ok.equal(s.usable,false)
         ok.deepEqual(d.computed.results.qualified,[])
       }
       g.check(empty?{...d,observed:{...d.observed,consistent:false}}:d,kind)
       ok.equal(s.usable,d.computed.timing_usable)
    }else if(group===134){
       const r=old[j]
       ok.deepEqual([x.stage,x.end,s.polls,s.gap_ns,s.event_excess,s.usable],
                    [r.stage,r.observed_end_ns,r.polls,r.gap_ns,r.event_excess,r.usable])
       ok.deepEqual(x.rows,r.vectors.map(([a,pre,w,inner,t,tail])=>[a,a+pre,a+pre+w,a+pre+w+tail,t]))
    }else{
       const k=[96,83,'matched','drawn'][j],item=d[j]
       arr(item,4)
       ok.equal(x.stage,k);ok.equal(item[0],k)
       for(const h of item.slice(1,3))ok(typeof h==='string'&&/^[0-9a-f]{64}$/.test(h))
       ok.equal(item[3],x.rows.length*4177920)
       ok.equal(s.usable,true)
    }
    return [x.stage,out.polls,out.gap_ns,out.usable]
 })
}
if(require.main===module){
 ok.equal(process.argv.length,3)
 const input=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
 console.log('Relative measurement checks',JSON.stringify(check(input,'local review')),'No duration result')
}
module.exports={meter,check,series,poll,retry}
