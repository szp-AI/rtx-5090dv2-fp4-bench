'use strict'
// Independent max-plus closure and reverse-order construction, picoseconds.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const inflate=require('node:zlib').gunzipSync,hash=x=>require('node:crypto').createHash('sha256').update(x).digest('hex')
const home=fs.existsSync(path.join(__dirname,'rot_signal.cjs'))?__dirname:path.resolve(__dirname,'../public')
const compatible=require(path.join(home,'rot_signal.cjs')).compatible
const keys=['retry','standby','regular','between'],ok=v=>Number.isSafeInteger(v)&&v>=0
const sum=v=>v.reduce((x,y)=>x+y,0)
function load(root,mode){
 const bytes=name=>fs.readFileSync(path.join(root,'r74',name))
 const manifest=bytes('catalog74.json')
 a.equal(hash(manifest),'0bcd6e4c17a0ed5d344ccb013fa7eb390f82c5304d7eafdd3cd4b9a47ba89b31')
 const m=JSON.parse(manifest)[mode]
 const buffer=Buffer.alloc(m.size)
 let end=buffer.length
 for(let i=m.parts.length-1;i>=0;i--){
    const row=m.parts[i]
    a.equal(row.name,mode+String(i).padStart(2,'0')+'.json.gz')
    const data=bytes(row.name)
    a.equal(row.stored,hash(data))
    const v=JSON.parse(inflate(data)),p=Buffer.from(v.bytes,'base64')
    a.equal(v.sequence,i);a.equal(v.mode,mode);a.equal(row.raw,hash(p))
    a.equal(row.length,p.length);a.equal(end-p.length,v.offset)
    end-=p.length;p.copy(buffer,end)
 }
 a.equal(end,0);a.equal(hash(buffer),m.capture)
 const plain=inflate(buffer)
 a.equal(hash(plain),m.logical)
 return JSON.parse(plain)
}
function monitors(d){
 const {paired_queries:all,rechecks:re,samples,checkpoints:cp,segment:s}=d
 let j=0,lastMask=3,l=0
 a.equal(cp.length,s.rows.length+16)
 const kind=[]
 for(const [i,x]of samples.entries()){
   a(x.limit===400&&x.enforced===400&&x.C>0&&x.C<63&&x.compute<.5&&x.external<35)
   const retry=x.retry_bad>0
   let rule=[[x.start_ns,x.e0_ns,0]],label='regular'
   if(retry){
      const [which,delay,n,p,q]=re[l++]
      a(i===which&&n===x.retry_bad&&ok(delay)&&delay<350000000)
      a(p.census0_ns===x.start_ns&&q.census0_ns>=p.power1_ns+delay&&q.census0_ns<=q.census1_ns&&q.census1_ns<=x.e0_ns)
      rule=[[p.census1_ns,p.power0_ns,n],[p.power1_ns+88000000,q.census0_ns,0]]
      label='retry'
   }
   for(const [lo,hi,faults] of rule){
      const row=all[j++]
      a(row.length===10&&row.every(ok))
      const [n,m,b,c,e,f,x,y,t,w]=row
      a(n===i&&m===(x>0)+2*(y>0)&&w===faults&&t>=w&&Math.max(x,y)<=t&&t<=x+y)
      a((m&lastMask)!==0&&(m===3||lastMask===3))
      a(lo<=b&&b<=c&&c<=e&&e<=f&&f<=hi&&f-b<250000000)
      if(!(m&1)){a(e-c>=90000000&&!retry);label='standby'}
      lastMask=m
   }
   kind.push(label)
 }
 a(j===all.length&&l===re.length)
 const info=[]
 let through=0,h=-1e9,count=0
 for(const [k,[b,m]]of cp.entries()){
    const i=k-13
    a(ok(b)&&b>=through)
    const active=i>=0&&i<s.rows.length
    if(!active||b>=h+205000000){
       a.equal(m,count++);const x=samples[m]
       a(b===x.start_ns&&b<x.sample_ns&&x.sample_ns<=d.end_ns)
       through=x.sample_ns;h=b
    }else{a.equal(m,-1);through=b}
    if(!active)continue
    a(b>=(i?s.rows[i-1][3]:s.boot_ns)&&through<=s.rows[i][0])
    if(i>=3)a(through<=s.rows[i-3][5])
    info.push([m<0?'between':kind[m],b*1000,through*1000])
 }
 a.equal(count,samples.length)
 return info
}
function closure(low,high){
 const b=new Float64Array(36).fill(-Infinity)
 for(let i=0;i<6;i++){
    const u=i===5?0:i,v=i===5?5:i+1
    b[i*7]=0;b[u*6+v]=low[i];b[v*6+u]=-high[i]
 }
 for(let k=0;k<6;k++)for(let i=0;i<36;i+=6)for(let j=0;j<6;j++)
   b[i+j]=Math.max(b[i+j],b[i+k]+b[k*6+j])
 for(let i=0;i<6;i++)a.equal(b[7*i],0)
 return b
}
function upper(d,stop,nxt){
 const v=[]
 for(let j=0;j<36;j+=6)v.push(Math.min(stop-d[j+5],nxt[0]-d[j+1],nxt[1]-d[j+3],nxt[2]-d[j+5]))
 return v
}
function lower(d,begin,r,prev){
 const v=[]
 for(let k=0;k<6;k++)v.push(Math.max(Math.max(prev[0],begin)+d[k],prev[1]+d[k+12],Math.max(prev[2],r)+d[k+24]))
 return v
}
function pair(d,b,earlier,later,before,after){
 // For a cross-row difference, close the two boundary rings through all
 // stream edges, including the edge through the fixed reference time.
 const across=(j,i)=>Math.max(before[i]-later[j],
    ...[0,2,4].map(k=>d[j*6+k+1]+b[k*6+i]))
 const intervals=[
    [Math.max(d[29],earlier[5]-later[4]),Math.min(-d[34],later[5]-earlier[4])],
    [Math.max(b[15],before[3]-after[2]),Math.min(-b[20],after[3]-before[2])],
    [earlier[5]-after[2],-across(5,2)],
    [across(4,3),after[3]-earlier[4]]
 ]
 const overlap=[0,1].map(i=>Math.max(0,Math.min(...intervals.map(x=>x[i]))))
 const gap=[across(3,2),after[2]-earlier[3]]
 a(0<=gap[0]&&gap[0]<=gap[1]&&overlap[0]<=overlap[1])
 return [gap,overlap]
}
function bounds(s,info,r){
 const q=s.rows,n=q.length,latest=[]
 const lo=x=>Math.max(0,x*(1000-r)-2e6),hi=x=>x*(1000+r)+2e6
 const matrix=x=>closure(x.slice(8).map(lo),x.slice(8).map(hi))
 let next=[Infinity,Infinity,Infinity]
 for(let i=n-1;i>=0;i--){
    const x=q[i],u=latest[i]=upper(matrix(x),x[5]*1000,next)
    next=[u[0],u[2],u[4]]
 }
 const groups={}
 for(const tag of keys)groups[tag]={n:0,min_gap:null,max_gap:0,sum_gap:[0,0],positive:0,large:[0,0],
      overlap:[0,0],sum_overlap:[0,0],in_check:[0,0]}
 let past=[0,0,0],left,low,reserved_ps=0,compute_min_ps=0,return_min_ps=0
 for(let i=0;i<n;i++){
    const x=q[i],g=matrix(x),u=lower(g,1000*x[1],1000*(i===n-1?x[3]:q[i+1][2]),past)
    a(u.every((e,k)=>ok(e)&&e<=latest[i][k]&&ok(latest[i][k])))
    past=[u[1],u[3],u[5]]
    compute_min_ps+=lo(x[10])
    if(i){
      const y=q[i-1],[gap,overlap]=pair(left,g,low,latest[i-1],u,latest[i])
      a(hi(y[11])+hi(y[12])<=gap[0]+lo(x[10]))
      reserved_ps+=Math.min(lo(y[11]),gap[0]);return_min_ps+=lo(y[12])
      const [tag,b,e]=info[i],v=groups[tag]
      v.n++;v.positive+=+(gap[0]>0)
      v.min_gap=Math.min(v.min_gap??Infinity,gap[0]);v.max_gap=Math.max(v.max_gap,gap[1])
      for(let t=0;t<2;t++){
         v.large[t]+=+(gap[t]>=1e10)
         v.overlap[t]+=+(overlap[t]>0)
         v.sum_overlap[t]+=overlap[t];v.sum_gap[t]+=gap[t]
         const end=t?low[3]:latest[i-1][3]
         v.in_check[t]+=Math.max(0,Math.min(e-b,e-end))
      }
    }
    left=g;low=u
 }
 const first=q[0],last=q.at(-1),head_ps=1000*(first[1]-s.start_ns)+lo(first[8])+lo(first[9]),
       tail_ps=1000*(s.end_ns-last[5])+lo(last[11])+lo(last[12])
 const uncovered_max_ps=(s.end_ns-s.start_ns)*1000-(head_ps+tail_ps+reserved_ps+compute_min_ps)
 a(ok(uncovered_max_ps))
 const overlap_min_ps=Math.max(0,return_min_ps-uncovered_max_ps)
 const fraction_ppm_floor=Number(BigInt(overlap_min_ps)*1000000n/BigInt(return_min_ps))
 return {groups,head_ps,tail_ps,compute_min_ps,return_min_ps,reserved_ps,uncovered_max_ps,overlap_min_ps,fraction_ppm_floor}
}
function analyze(d,mode){
 const s=d.segment,q=s.rows,n=q.length
 a(d.tag==='late'&&d.mode===mode&&d.after_release&&d.complete&&d.final_check&&d.seen)
 a(n===(mode==='pilot'?2048:58944)&&s.units===n&&s.guards&&s.errors===0&&s.words===4177920*n)
 const info=monitors(d),at=[],ahead=[],rest=[],check=[],short=[]
 for(const [i,v]of q.entries()){
   a(v.length===14&&v.every(ok)&&v.slice(8).every(compatible))
   a(s.boot_ns<=v[0]&&v[0]<v[1]&&v[1]<=v[2]&&v[2]<=v[3]&&v[3]<=v[5]&&v[5]<=v[6]&&v[6]<=v[7]&&v[7]<=s.drain_ns)
   a(v[2]<=v[4]&&v[4]<=v[5]&&(i+1<n?q[i+1][2]<=v[4]&&v[4]<=q[i+1][3]:v[3]<=v[4]))
   a(Math.abs(sum(v.slice(8,13))-v[13])<=6000)
   const [k,b,e]=info[i],long=k==='retry'||k==='standby'
   if(!i){a(!long);continue}
   a.equal(long,q[i-1][11]>=1e7)
   if(long){
     a(i>=12&&i<n-12&&(!at.length||i-at.at(-1)>24))
     at.push(i);ahead.push(q[i-1][11]);check.push((e-b)/1000)
   }else{rest.push(q[i-1][11]);short.push((e-b)/1000)}
 }
 const neighbors={}
 for(let k=-12;k<=12;k++){
   const v=at.map(i=>q[i+k][10])
   neighbors[k]={total_ns:sum(v),min_ns:Math.min(...v),max_ns:Math.max(...v),faster:at.filter(i=>q[i][10]<q[i+k][10]).length}
 }
 const envelope={}
 for(const r of [0,1,5,10])envelope[r]=bounds(s,info,r)
 return {schema:'ordered-return-1',mode,n,duration_ns:s.end_ns-s.start_ns,checkpoints:d.checkpoints.length,
    samples:d.samples.length,paired:d.paired_queries.length,rechecks:d.rechecks.length,
    retries_with_16:d.rechecks.filter(x=>x[2]===16).length,special:at.length,adjacent:n-1,
    compute_ns:sum(q.map(x=>x[10])),return_ns:sum(q.slice(0,-1).map(x=>x[12])),
    post_event_ns:[Math.max(...rest),Math.min(...ahead)],
    checks_ns:[Math.max(...short),Math.min(...check),Math.max(...check),sum(check)],envelope,neighbors,
    next_milli:Number(BigInt(at.length)*70093866270720n/BigInt(neighbors[0].total_ns)),qualification:null}
}
function compute(root){
 return Object.fromEntries(['pilot','duration'].map(k=>[k,analyze(load(root,k),k)]))
}
if(require.main===module){
 const data=compute(process.argv[2])
 a.deepEqual(data,JSON.parse(fs.readFileSync(path.join(__dirname,'return_gap.json'))))
 console.log('Two timelines',data.pilot.special,data.duration.special,data.duration.next_milli)
}
module.exports={load,analyze,compute,closure,pair,upper,lower,monitors}
