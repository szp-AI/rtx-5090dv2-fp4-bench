// Offline replay from the original published batches. All rate tests use BigInt.
'use strict'
const {readFileSync:read}=require('node:fs'),path=require('node:path')
const {createHash}=require('node:crypto'),{gunzipSync:unzip}=require('node:zlib')
const assert=require('node:assert/strict')
const {join}=path, hash=b=>createHash('sha256').update(b).digest('hex')
const W=4177920,OPS=2n*BigInt(W)*(1n<<23n)
const step=[0,500,1000,10000,20000,50000],gate=23117824n,target=3352n
const check=x=>assert.ok(x)
function tests(w,t){
  check(Number.isSafeInteger(w)&&w>0&&Number.isSafeInteger(t)&&t>0)
  const a=BigInt(w)*OPS, b=BigInt(t)*1000n
  return [10000n*a>gate*b,a>=target*b]
}
function limits(w){
  return [0,1].map(i=>{
    let lo=1,hi=w*40000000
    while(hi>lo+1){
      const mid=Math.trunc((hi+lo)/2)
      if(tests(w,mid)[i])lo=mid;else hi=mid
    }
    check(tests(w,lo)[i]&&!tests(w,hi)[i])
    return lo
  })
}
function matrix(){return [step.map(()=>0),step.map(()=>0)]}
function tally(dst,w,t){
  check(Number.isSafeInteger(t)&&t>50000&&t<1400000000)
  for(let i=0;i<step.length;i++){
    const [x,y]=tests(w,t-step[i])
    dst[0][i]+=Number(x);dst[1][i]+=Number(y)
  }
}
function source(root){
 const pin=read(join(__dirname,'event_sources.json'))
 assert.equal(hash(pin),'6c792b2a2caae6839a29e799f74b490859a74de7d109756e70fdf81a2e305bd6')
 const index=new Map(),used=new Set()
 function take(k,h){
   const buf=read(join(root,k))
   assert.equal(hash(buf),h,k);used.add(k)
   return buf
 }
 for(const [r,h]of Object.entries(JSON.parse(pin))){
   const rows=take('r'+r+'/SHA256SUMS',h).toString('ascii').trimEnd().split(/\r?\n/)
   for(const row of rows){
     const [,sum,name]=/^([0-9a-f]{64})  ([a-zA-Z0-9._-]+)$/.exec(row)
     const k='r'+r+'/'+name
     check(!index.has(k));index.set(k,sum)
   }
 }
 function get(r,name){
   const k='r'+r+'/'+name
   check(index.has(k))
   const b=take(k,index.get(k))
   return JSON.parse(k.endsWith('.gz')?unzip(b):b)
 }
 function combined(tag){
   const r=tag?74:75,c=get(r,'catalog'+r+'.json'),m=tag?c[tag]:c
   let bytes=m.size
   const pieces=Array(m.parts.length)
   for(let i=pieces.length-1;i>=0;i--){
     const d=m.parts[i],file=(tag||'part')+String(i).padStart(tag?2:3,'0')+'.json.gz'
     assert.equal(d.name,file)
     assert.equal(index.get('r'+r+'/'+file),d.stored)
     const obj=get(r,file)
     if(tag)assert.equal(obj.mode,tag)
     const part=Buffer.from(tag?obj.bytes:obj.b,'base64')
     assert.equal(tag?obj.sequence:obj.i,i)
     assert.equal(part.length,tag?d.length:d.size)
     bytes-=part.length;assert.equal(tag?obj.offset:obj.left,bytes)
     assert.equal(hash(part),tag?d.raw:d.sha)
     pieces[i]=part
   }
   assert.equal(bytes,0)
   const b=Buffer.concat(pieces)
   assert.equal(hash(b),tag?m.capture:m.sha)
   const raw=unzip(b);assert.equal(hash(raw),m.logical)
   return JSON.parse(raw)
 }
 return {get,combined,used}
}
function scan(root){
 const {get,combined,used}=source(root),series={},bins=[],best={48:[],2048:[]},duration_checks=[]
 let groups=0,jobs=0,events=0
 for(const batch of [1,4]){
   bins.push({batch,rows:0,jobs:0,gate_goal_ns:limits(batch),min_ns:Infinity,
              archive:null,sensitivity:matrix()})
 }
 function register(name,w,list,size,roll=false){
   check(!series[name]&&list.length===size)
   const byKey=new Map(),bin=bins[w===1?0:1],sensitivity=matrix()
   let smallest_ns=Infinity,sum_ns=0,least=Infinity,hits=0,run=0
   for(const [i,[key,v]] of list.entries()){
     check(typeof key==='string'&&key.length>0)
     tally(sensitivity,w,v)
     sum_ns+=v;smallest_ns=Math.min(smallest_ns,v)
     if(!byKey.has(key))byKey.set(key,[])
     byKey.get(key).push(v)
     if(roll){
       run+=v
       if(i>=2048)run-=list[i-2048][1]
       if(i>=2047){least=Math.min(least,run);hits+=Number(tests(2048,run)[0])}
     }
   }
   if(roll)duration_checks.push([name,size-2047,least,hits])
   for(const [key,a]of byKey){
     groups++
     a.sort((a,b)=>a-b)
     for(const k of [48,2048])if(a.length*w>=k){
       let total=0
       for(let j=0;j*w<k;j++)total+=a[j]
       best[k].push([total,name,key])
     }
   }
   series[name]={batch:w,samples:size,smallest_ns,sum_ns,sensitivity}
   if(smallest_ns<bin.min_ns||(smallest_ns===bin.min_ns&&name<bin.archive)){
     bin.min_ns=smallest_ns;bin.archive=name
   }
   for(let i=0;i<2;i++)sensitivity[i].forEach((x,j)=>{bin.sensitivity[i][j]+=x})
   bin.rows+=size;bin.jobs+=size*w;jobs+=size*w;events+=size
   return sum_ns
 }
 function health(d){
   for(const k of ['seen','after_release','complete','final_check'])assert.equal(d[k],true)
   check(d.samples.length>=15)
   for(const s of d.samples)check(s.limit===400&&s.enforced===400&&s.C>0&&s.C<63)
 }
 function batch(d,key,w,n,phases){
   health(d);let prev=0
   const rows=[],sections=new Set()
   for(const x of d.rows){
     check(prev<=x.include_start&&x.begin_ns>x.include_start&&x.end_ns>x.begin_ns&&
       x.checked_ns>x.end_ns&&x.checked_ns<d.end_ns&&x.end_ns-x.begin_ns===x.wall_ns)
     prev=x.checked_ns
     check(x.errors===0&&(x.guard??x.boundaries)===true)
     if(!phases.includes(x.phase)){check(['warm','layout','prime','primer'].includes(x.phase));continue}
     sections.add(x.phase)
     check(x.words===w*W&&x.index>0)
     rows.push([x.tag,x.event_ns])
   }
   assert.equal(sections.size,phases.length)
   register(key,w,rows,n)
 }
 function transfer(d,key,n,roll=false){
   health(d);let last=0
   const rows=[]
   for(const s of d.segments??[d.segment]){
     check(s.errors===0&&s.guards===true&&s.words===s.rows.length*W)
     check(s.start_ns>last&&s.start_ns<s.end_ns&&s.end_ns<=d.end_ns);last=s.end_ns
     if(s.run?.[0]==='warm')continue
     check(roll?!s.run:s.run[0]==='paired')
     for(const r of s.rows){
       check(r.length===14&&r[10]>0&&r[10]<1e9&&
          Math.abs(r[13]-r[12]-r[11]-r[10]-r[9]-r[8])<=6000)
       rows.push([roll?'q0':s.run[3],r[10]])
     }
   }
   return register(key,1,rows,n,roll)
 }
 const p=['plain','profiled']
 for(const [k,n]of Object.entries({paired:64,panel12:180,panel24:180,measured:80}))
   batch(get(64,k+'.json.gz'),'64-'+k,4,n,k==='paired'?['paired']:['screen','holdout'])
 for(const [r,n]of [[65,576],[71,1728],[78,2304]])
   batch(get(r,(r===65?'capture':'capture'+r)+'.json.gz'),String(r),1,n,p)
 for(const [r,n]of [[67,192],[69,432],[75,576]])
   batch(r===75?combined(null):get(r,'capture'+r+'.json.gz'),String(r),4,n,['measure'])
 batch(get(72,'capture72.json.gz'),'72',1,588,['score'])
 batch(get(72,'series72.json.gz'),'72-series',1,1764,['score'])
 for(const k of ['first73','second73','capture70'])
   transfer(get(Number(k.slice(-2)),k+'.json.gz'),k,k==='capture70'?1536:2048)
 const s=get(66,'summary.json'),stats=get(66,'steady.json'),times=[]
 for(let i=0;i<8;i++){
   const xs=get(66,'bands0'+i+'.json.gz')
   check(xs.length===(i<7?8192:224))
   xs.forEach(r=>{check(r.length===4);times.push(['q0',r[3]])})
 }
 check(s.mode==='duration'&&s.monitor.reported_limit_W===400&&s.monitor.guards_observed===true&&
       s.monitor.peak_C>0&&s.monitor.peak_C<63&&s.receipts.controls_separate===true)
 for(const v of [s.receipts.checked_words/W,s.receipts.matched_batches*16,s.receipts.matched_shot_pairs,
                 stats.complete,s.receipts.unique_outputs])assert.equal(v,57568)
 assert.equal(register('66',1,times,57568,true),stats.event_ns)
 for(const k of ['pilot','duration']){
   const v=get(74,'analysis74.json')[k],z=combined(k)
   check(z.mode===k&&v.ready===true)
   assert.equal(transfer(z,'74-'+k,k==='pilot'?2048:58944,true),v.event_ns)
 }
 for(const k of Object.keys(best)){
   const a=best[k].sort((a,b)=>a[0]-b[0]||(a[1]<b[1]?-1:a[1]>b[1]?1:a[2]<b[2]?-1:1))
   best[k]=[a.length,...a[0]]
 }
 check(used.size===263)
 return {schema:'fp4-event-replay-1',series,unit_ops:Number(OPS),gate_1e4:Number(gate),target:Number(target),
   groups,best,duration_checks,offset_ns:step,widths:bins,events,jobs,words:String(jobs*W),qualification:null}
}
if(require.main===module){
 assert.equal(process.argv.length,3)
 const out=scan(process.argv[2])
 assert.deepEqual(out,JSON.parse(read(join(__dirname,'event_floor.json'))))
 console.log('Event replay:',out.events,out.jobs,out.words,out.groups)
}
module.exports={scan,tests,limits,tally,matrix}
