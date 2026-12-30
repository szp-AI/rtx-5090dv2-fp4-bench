'use strict'
// Independent scheduling, telemetry and integer timing comparison. No hardware access.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const crypto=require('node:crypto'),ok=require('node:assert/strict')
const local=k=>path.join(__dirname,k)
const root=fs.existsSync(local('six_pilot.py'))?__dirname:local('../public')
const evidence=require(path.join(root,'stream_exact.cjs')),spacing=require(path.join(root,'pdh_spacing.cjs'))
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const file=k=>fs.readFileSync(fs.existsSync(local(k))?local(k):path.join(root,k))
const read=k=>JSON.parse(k.endsWith('.gz')?z.gunzipSync(file(k)):file(k))
const encode=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)
const nonneg=n=>Number.isSafeInteger(n)&&n>=0
const W=510*128*64,OPS=BigInt(W)*2n*128n*65536n,CUT=3352000n
const NS=1000000000,axes=['wall_ns','event_ns','checked_ns']
const version='mosaic-five-cyclic-1',widths=[64,128,256,512]
const types=['q0','p','u','c','m'],tag=(t,w)=>t==='q0'?t:t+w
const tags=Array.from(new Set(widths.flatMap(w=>types.map(t=>tag(t,w)))))
const den=13650
const hashes=('six_deck.py six_deck.json six_match.py six_pilot.py six_dual.cjs six_rehearse.py '+
  'stream_protocol.py fp4_choices.py six_build.py six_scale_build.py stream_device.py '+
  'stream_meter.py precheck.py client_watch.py pdh_pair.py pdh_spacing.py section_limits.py '+
  'stream_exact.cjs pdh_spacing.cjs six_study.json.gz six_scale.json.gz six_h.cu '+
  'six_scale_h.cu stream_plan.json fp4_inputs.json twelve_inputs.json').split(' ')
hashes.push(...('six_match.json mosaic6.py mosaic6.json mosaic6.cu mosaic_host.py mosaic_ref.cu '+
  'basis_host.in scale_trace.py scale_trace.json mosaic_setup.py mosaic_inputs.json mosaic_plan.py '+
  'mosaic_pilot.py mosaic_test.py mosaic_dual.cjs').split(' '))
function geometry(){
  const q=read('stream_plan.json').arms.q0,old=read('six_scale.json.gz'),m=read('mosaic6.json')
  const arms={q0:{grid:q.grid,nt:q.nt,reg:q.reg,source:q.source,image:q.image,ptx:q.ptx}}
  ok(q.nt===128&&q.grid===510&&q.reg===134)
  const [source,ptx,image,,reg,st,ld,wr]=old.details.prmt_h_012345_64
  ok(reg===62&&!st&&!ld&&!wr&&sha(file('six_scale_h.cu'))===source)
  for(const nt of widths){
    const grid=32*170/(nt/32)
    arms['p'+nt]={nt,grid,source,ptx,image,reg}
    for(const [t,name] of [['u','u64d1s0o031425'],['c','block64d1r1o012345'],['m','block64d1r1o031425']]){
      const q=m.rows[name]
      ok(q.reg===62&&q.paths.length===3&&q.paths.every(p=>p.sync===Number(t==='u')&&
         p.move===0&&p.instructions-p.sync===389&&p.gaps[0]===6&&p.gaps[1]===6))
      if(t!=='u')ok.equal(q.source,sha(file(t==='c'?'mosaic_ref.cu':'mosaic6.cu')))
      arms[t+nt]={nt,grid,source:q.source,reg:q.reg,image:q.image,text:q.text}
    }
  }
  ok.equal(new Set(Object.values(arms).map(x=>x.image)).size,5)
  return arms
}
const gcd=(a,b)=>b?gcd(b,a%b):Math.abs(a)
const frac=(a,b)=>[a/gcd(a,b),b/gcd(a,b)]
function mul(x,y){const v=x*y;ok(Number.isSafeInteger(v));return v}
function div(x,y){ok(Number.isSafeInteger(x)&&Number.isSafeInteger(y));ok.equal(Math.abs(x%y),0);return x/y}
const weights=[]
function bridge(s,l,r){
  // Integer elimination. Last column models drift between scheduled probe ordinals.
  const z=[...Array(10).keys()].map(i=>{
    const row=Array(20).fill(0),t=i<5?i:9-i
    row[t]=1
    const u=i===0?l:i===5?r:i<5?t-1:t+1
    if(u>0)row[4+u]=1
    row[9]=i<5?5*i:26*(7-2*s)+5*(i-5)
    row[10+i]=1;return row
  })
  const original=z.map(a=>a.slice(0,10))
  let d=1
  for(let j=0;j<10;j++){
    const k=z.findIndex((a,y)=>y>=j&&a[j]!==0)
    if(k<0)return null
    const swap=z[j];z[j]=z[k];z[k]=swap
    const v=z[j][j]
    for(let i=0;i<10;i++)if(i!==j)z[i]=z[i].map((a,n)=>n===j?0:div(mul(v,a)-mul(z[i][j],z[j][n]),d))
    d=v
  }
  let norm=0,vmax=0
  const vec={}
  for(let i=0;i<5;i++)for(let j=i+1;j<5;j++){
    const v=z[i].slice(10).map((a,k)=>a-z[j][k+10])
    for(let col=0;col<10;col++)
      ok.equal(sum(v.map((u,k)=>u*original[k][col]))+0,d*((col===i)-(col===j))+0)
    norm=Math.max(norm,sum(v.map(Math.abs)));vmax=Math.max(vmax,sum(v.map(t=>mul(t,t))))
    if(l===4&&r===0){
      vec[i+','+j]=v.map(x=>div(x*den,d))
      vec[j+','+i]=v.map(x=>div(-x*den,d))
    }
  }
  if(l===4&&r===0)weights[s]=vec
  return [frac(norm,Math.abs(d)),frac(vmax,mul(d,d))]
}
const bridges=widths.map((w,s)=>{
  const rows={}
  for(let l=0;l<5;l++)for(let r=0;r<5;r++){
    const x=bridge(s,l,r)
    if(x)rows[l+','+r]=x
  }
  const best=i=>Object.keys(rows).sort((a,b)=>rows[a][i][0]*rows[b][i][1]-rows[b][i][0]*rows[a][i][1])
  ok.equal(best(1)[0],'4,0');ok.equal(best(0)[0],'2,2')
  ok.equal(Object.keys(rows).length,21)
  return {invertible:21,cyclic:rows['4,0'],center:rows['2,2'],self_bridge:rows['0,4']}
})
function build(){
  const deck=read('mosaic_inputs.json')
  ok(deck.device_run===false&&deck.samples.length===7&&new Set(deck.seeds).size===7&&deck.seeds.length===7)
  const seeds=new Set([...read('six_deck.json').seeds,...['fp4_inputs.json','twelve_inputs.json'].flatMap(k=>Object.values(read(k)).flatMap(x=>x.seeds))])
  const known=new Set()
  for(let i=0;i<7;i++){
    const s=deck.seeds[i],a=deck.samples[i]
    ok(typeof s==='string'&&BigInt(s)>=2n**63n&&BigInt(s)<2n**64n&&!seeds.has(s))
    ok(a.words===W&&a.rounds===(i?32768:1)&&a.errors===0&&a.input_sha256.length===2)
    for(const h of [a.output_sha256,...a.input_sha256]){
      ok(/^[0-9a-f]{64}$/.test(h)&&!known.has(h));known.add(h)
    }
  }
  const id=sha(encode(deck))
  const order=types.map(k=>[sha(version+'/'+id+'/'+k),k]).sort().map(x=>x[1])
  const seq=[]
  for(let j=0;j<22;j++)for(let k=0;k<17;k++){
    const what=!j?'layout':j===21?'warmup':'scale'
    seq.push([what,j===0?0:j===21?1:j+6,-1,tags[j%2?16-k:k],1])
  }
  const hit={},pre={},slots=new Set(),sums=new Set()
  for(let i=0;i<1040;i++){
    const j=Math.floor(i/208),part=Math.floor(i%208/26),side=Number(part>=4),pos=i%26
    const slot=Math.min(part,7-part),w=widths[(j+(slot>1?5-slot:slot))%4]
    let phase,who
    if(pos%5!==0){
      phase='lead'+pos%5;who=tag(order[(j+pos%5)%5],widths[pos%5-1])
    }else{
      const rank=(pos/5+4)%5,q=side?4-rank:rank
      const dist=q%2?(q+1)/2:-q/2
      phase=pos?'probe':'bridge'
      who=tag(order[(j+dist+5)%5],w)
      if(pos){
        const previous=seq.at(-5)[3];ok.notEqual(previous,who)
        const key=[w,who,previous].join('.')
        pre[key]=(pre[key]||0)+1
        slots.add([w,who,side,rank].join('.'))
        const last=seq.slice(-4).flatMap(x=>Array(x[4]).fill(x[3]))
        ok.equal(last.length,16);hit[j]??=new Set();hit[j].add(encode(last))
        if(side){
          const mirror=374+208*j+212-i%208
          ok.equal(seq[mirror][3],who)
          sums.add(seq.length+mirror-416*j)
        }
      }
    }
    seq.push([phase,2+j,side,who,4])
  }
  ok.equal(slots.size,200);ok.equal(sums.size,1)
  ok(Object.values(hit).every(u=>u.size===1))
  for(const n of [2,3])ok.equal(Object.values(pre).filter(x=>x===n).length,40)
  const source=Object.fromEntries(hashes.map(k=>[k,sha(file(k))]))
  const num=k=>seq.filter(r=>r[0]===k).length,work=sum(seq.map(r=>r[4]))
  const exposure={epochs:5,rows:seq.length,launches:work,full_launches:work-17,verified_words:work*W,
    scale_words:num('scale')*W,scored_batches:num('probe'),scored_launches:num('probe')*4,
    common_preceding_launches:16,contrasts_per_axis:200,assignment:sha(encode(seq)),direct_threshold_ns:Number(4n*OPS/CUT)}
  const plan={schema:version,device_run:false,arms:geometry(),order,deck:id,bridges,den,exposure,goal_milli:Number(CUT),
    ops:Number(OPS),words:W,max_seconds:175,source}
  ok.equal(encode(plan),file('mosaic_plan.json').toString())
  return {plan,seq,id:sha(encode(plan))}
}
function clocks(d){
  const sensor=d.samples,cp=d.checkpoints
  ok(d.seen===true&&d.final_check===true&&d.after_release===true&&
    nonneg(d.end_ns)&&d.end_ns<175*NS&&sensor.length>=15&&cp.length===2843)
  ok(sensor[11].start_ns>=11900000000&&sensor[0].delta_mJ===0&&sensor[0].start_ns>0)
  let pos=0,prev=-NS,last=0,extra=0,ends=[]
  function status(s,idle,normal){
    const ext=normal?'start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad':'census0_ns census1_ns power0_ns power1_ns'
    ok.deepEqual(Object.keys(s).sort(),('W limit enforced C util clock flags external compute new_mixed '+ext).split(' ').sort())
    ok(Object.values(s).every(x=>Number.isFinite(x)&&x>=0))
    ok([...ext.split(' '),'C','util','clock','flags','new_mixed'].every(k=>nonneg(s[k])))
    const [a,b,c,e]=ext.split(' ').map(k=>s[k])
    ok(a<=b&&b<=c&&c<=e)
    ok(s.W>0&&s.W<2000&&s.C<63&&s.limit===400&&s.enforced===400&&!(s.flags&232)&&
      s.external<35&&s.compute<=s.external&&s.compute<.5&&s.util<=100)
    if(idle)ok(s.W<170&&s.C<60&&s.util<25)
  }
  for(let j=0;j<cp.length;j++){
    const [t,id]=cp[j]
    ok(cp[j].length===2&&nonneg(t)&&last<=t&&t<=d.end_ns)
    const due=j<13||j>=2841||t-prev>=205000000
    ok.equal(id,due?pos:-1)
    last=t
    if(due){
      const s=sensor[pos],earlier=sensor[pos-1]
      status(s,pos<12,true)
      ok(s.start_ns===t&&s.sample_ns<=d.end_ns)
      if(earlier){
        ok(s.start_ns>earlier.sample_ns&&s.delta_mJ>=earlier.delta_mJ)
        if(pos<12)ok(s.start_ns-earlier.sample_ns>=990000000)
      }
      if(pos>=4)ok(sensor.slice(pos-4,pos+1).some(x=>x.external<15))
      if(s.retry_bad){
        const r=d.rechecks[extra++], [ix,delay,count,a,b]=r
        ok(r.length===5&&ix===pos&&nonneg(delay)&&delay<350000000&&count===s.retry_bad)
        status(a,pos<12,false);status(b,pos<12,false)
        ok(t===a.census0_ns&&a.power1_ns+delay<=b.census0_ns&&b.census1_ns<=s.e0_ns&&
           s.e1_ns<=b.power0_ns&&b.power1_ns<=s.sample_ns)
        for(const k of ['external','compute','new_mixed'])ok.equal(s[k],Math.max(a[k],b[k]))
        for(const k of 'W limit enforced C util clock flags'.split(' '))ok.equal(s[k],b[k])
      }
      last=s.sample_ns;prev=t;pos++
    }
    ends.push(last)
  }
  ok(pos===sensor.length&&extra===d.rechecks.length)
  evidence.clientEvidence(d);evidence.counterEvidence(d);spacing.validate(d)
  return ends
}
function sum(q){return q.reduce((a,b)=>a+b,0)}
function summary(d){
  const records={},group={},control_ns={},fastest_ns={}
  const val=(r,k)=>k==='checked_ns'?r.checked_ns-r.include_start:r[k]
  for(const w of widths)group[w]=Array.from({length:5},()=>[])
  for(let i=374;i<d.rows.length;i+=26){
    const shots=d.rows.slice(i,i+26).filter(u=>u.phase==='probe')
    const w=Number(shots.find(u=>u.tag!=='q0').tag.slice(1))
    group[w][shots[0].index-2].push(...shots)
  }
  for(const w of widths){
    const arms={},pairs={}
    for(let a=0;a<5;a++){
      const t=types[a],key=tag(t,w),timing={}
      const rows=group[w].flat().filter(r=>r.tag===key)
      ok.equal(rows.length,10)
      for(const k of axes){
        const v=rows.map(r=>val(r,k)),ns=sum(v)
        timing[k]={total_ns:ns,min_ns:Math.min(...v),milli:Number(40n*OPS/BigInt(ns)),
          at_goal:v.filter(t=>BigInt(t)*CUT<=4n*OPS).length,sides:[0,1].map(s=>sum(rows.filter(r=>r.side===s).map(r=>val(r,k))))}
      }
      arms[t]={timing,capacity:d.device_capacity[key]}
      for(let b=a+1;b<5;b++){
        const other=tag(types[b],w)
        pairs[t+'-'+types[b]]=group[w].map(g=>{
          const p=g.findIndex(r=>r.tag===key),q=g.findIndex(r=>r.tag===other)
          const slot=Math.floor((d.rows.indexOf(g[0])-374)%208/26)
          const v=weights[slot][p+','+q]
          return [sum(v.map(Math.abs)),...axes.map(k=>[
            sum(g.map(r=>val(r,k)*((r.tag===key)-(r.tag===other)))),
            sum(g.map((r,j)=>mul(v[j],val(r,k))))])]
        })
      }
    }
    records[w]={arms,pairs}
  }
  for(const k of axes){
    const q=widths.map(w=>records[w].arms.q0.timing[k].total_ns)
    control_ns[k]=[Math.min(...q),Math.max(...q),Math.max(...q)-Math.min(...q)]
    fastest_ns[k]=Math.min(...d.rows.filter(r=>r.phase==='probe').map(r=>val(r,k)))
  }
  return {widths:records,control_ns,fastest_ns,den,contrast_axes:axes,observed_words:sum(d.rows.map(r=>r.words)),
    all_batch_time_ns:d.rows.at(-1).checked_ns-d.rows[0].include_start,qualification:null,continuous_seconds:null}
}
function audit(raw,fixture=false){
  const {plan,seq,id}=build()
  const d=JSON.parse(z.gunzipSync(raw))
  ok.deepEqual(Object.keys(d).sort(),('schema kind plan sources arms complete rows device_capacity end_ns samples checkpoints rechecks '+
         'seen final_check after_release gpu_clients pdh_pair pdh_spacing').split(' ').concat(fixture?['fixture']:[]).sort())
  if(fixture)ok.equal(d.fixture,true)
  ok.equal(d.schema,version);ok.equal(d.kind,fixture?'simulation':'observation')
  ok.equal(d.plan,id);ok.equal(d.complete,true)
  ok.deepEqual(d.arms,plan.arms);ok.deepEqual(d.sources,plan.source)
  ok.deepEqual(Object.keys(d.device_capacity).sort(),Object.keys(d.arms).sort())
  const capacity={}
  for(const [tag,g] of Object.entries(plan.arms)){
    const n=d.device_capacity[tag]
    ok(nonneg(n)&&n>=1&&n<=32&&n*g.nt<=1536&&n*g.nt*g.reg<=65536)
    capacity[tag]={max_active_blocks_per_sm:n,blocks_if_even:g.grid/170,warps_per_block:g.nt/32,measured_overlap:null}
  }
  const ends=clocks(d)
  let previous=ends[12]
  ok.equal(d.rows.length,1414)
  for(const [i,r] of d.rows.entries()){
    const [phase,index,side,tag,count]=seq[i]
    ok.deepEqual(Object.keys(r).sort(),('phase index side tag count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns').split(' ').sort())
    ok.deepEqual([r.phase,r.index,r.side,r.tag,r.count],seq[i])
    const {include_start:a,begin_ns:b,end_ns:c,checked_ns:e,event_ns:v,wall_ns:h}=r
    ok([a,b,c,e,v,h].every(nonneg)&&r.words===W*count&&r.errors===0&&r.boundaries===true)
    const j=2*i+13
    ok(previous<=a&&a<=d.checkpoints[j][0]&&ends[j]<=b&&b<c&&c<=d.checkpoints[j+1][0]&&ends[j+1]<=e&&e<=d.checkpoints[j+2][0]&&a<b&&e>c)
    ok(e-d.rows[i-i%512].include_start<100*NS&&h===c-b&&h<1400000000&&v>0&&v<1200000000&&999*v<=1000*(h+1000000)+2000000)
    previous=e
  }
  const s=d.samples,l=s.findLastIndex(x=>x.sample_ns<=d.rows[0].include_start),r=s.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns)
  ok(0<=l&&l<r&&r<s.length)
  const max_gap_ns=evidence.gapBound(s.slice(l,r+1),s[r].sample_ns)
  const elapsed_energy_ns_x2=s[r].e0_ns+s[r].e1_ns-s[l].e0_ns-s[l].e1_ns,energy_mJ=s[r].delta_mJ-s[l].delta_mJ
  ok(energy_mJ>0&&elapsed_energy_ns_x2>0&&max_gap_ns<=NS)
  return {...summary(d),kind:d.kind,plan:id,capacity,sample_bounds:[l,r],elapsed_energy_ns_x2,energy_mJ,
    max_gap_ns,peak_C:Math.max(...s.map(x=>x.C)),gap_ok:max_gap_ns<=NS,observations:s.length,capture:sha(raw)}
}
module.exports={audit,build,summary}
if(require.main===module){
  const a=process.argv.slice(2)
  if(a.length===0)console.log('Host plan',build().id,build().plan.exposure)
  else if(a.length===1&&a[0]==='--pipe'){
    const x=JSON.parse(fs.readFileSync(0))
    ok.equal(x.simulated,true)
    const blob=Buffer.from(x.source,'base64')
    ok.deepEqual(audit(blob,true),x.report);ok.throws(()=>audit(blob,false))
    const sample=JSON.parse(z.gunzipSync(blob))
    let tests=0
    for(const [object,k,v] of [[sample,'complete',false],[sample,'plan','bad'],[sample.rows[379],'count',1],[sample.rows[1413],'boundaries',false],
      [sample.rows[374],'phase','probe'],[sample.rows[377],'index',0],[sample.rows[31],'tag','q0_bad'],
      [sample.rows[50],'errors',1],[sample.rows[700],'event_ns',1e9],[sample.rows[820],'words',1],
      [sample.device_capacity,'m64',17],[sample.samples[0],'C',60],[sample.samples[35],'enforced',401],
      [sample.checkpoints[20],1,-10],[sample.gpu_clients.records.at(-1),7,1],[sample.pdh_pair.reads[0],1,0]]){
      const prev=object[k];object[k]=v
      ok.throws(()=>audit(z.gzipSync(encode(sample)),true))
      object[k]=prev;tests++
    }
    console.log('Simulated timing, checked',x.report.observed_words,'word slots, rejected',tests)
  }else{
    ok.equal(a.length,2)
    const result=audit(fs.readFileSync(a[0]))
    ok.deepEqual(result,JSON.parse(fs.readFileSync(a[1])))
    console.log('Short observation only',result.capture,result.observed_words,result.gap_ok)
  }
}
