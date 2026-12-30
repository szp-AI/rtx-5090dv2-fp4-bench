'use strict'
// Independent scheduling, telemetry and integer timing comparison. No hardware access.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const crypto=require('node:crypto'),ok=require('node:assert/strict')
const evidence=require('./stream_exact.cjs'),spacing=require('./pdh_spacing.cjs')
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const file=k=>fs.readFileSync(path.join(__dirname,k))
const read=k=>JSON.parse(k.endsWith('.gz')?z.gunzipSync(file(k)):file(k))
const encode=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)
const nonneg=n=>Number.isSafeInteger(n)&&n>=0
const W=510*128*64,OPS=BigInt(W)*2n*128n*65536n,CUT=3352000n
const NS=1000000000,axes=['wall_ns','event_ns','checked_ns']
const version='h-12-prior-mirror-1',widths=[64,128,256,512]
const names=['q0','q0_repeat',...widths.flatMap(w=>['h'+w,'p'+w])]
const physical=t=>t==='q0_repeat'?'q0':t
const hashes=('six_deck.py six_deck.json six_match.py six_pilot.py six_dual.cjs six_rehearse.py '+
  'stream_protocol.py fp4_choices.py six_build.py six_scale_build.py stream_device.py '+
  'stream_meter.py precheck.py client_watch.py pdh_pair.py pdh_spacing.py section_limits.py '+
  'stream_exact.cjs pdh_spacing.cjs six_study.json.gz six_scale.json.gz six_h.cu '+
  'six_scale_h.cu stream_plan.json fp4_inputs.json twelve_inputs.json').split(' ')
function geometry(){
  const q=read('stream_plan.json').arms.q0
  const arms={q0:{grid:q.grid,nt:q.nt,image:q.image,source:q.source,ptx:q.ptx,reg:q.reg}}
  ok(q.nt===128&&q.grid===510&&q.reg===134)
  for(const p of ['h','p']){
    const changed=p==='p'
    const d=read(changed?'six_scale.json.gz':'six_study.json.gz')
    const row=d.details[(changed?'prmt_':'')+'h_012345_64']
    const [source,ptx,image,,reg,st,ld,wr]=row
    ok.equal(source,sha(file(changed?'six_scale_h.cu':'six_h.cu')))
    ok.equal(d.gpu_runs,0);ok.equal(BigInt(d.work),OPS);ok.equal(d.outputs,W)
    ok(reg===62&&st===0&&ld===0&&wr===0&&row[9]===384&&row[14]===(changed?0:1))
    ok.deepEqual(row[15],changed?[[6,384]]:[[4,2],[6,380],[8,2]])
    for(const nt of widths)arms[p+nt]={nt,grid:32*170/(nt/32),source,image,ptx,reg}
  }
  ok.equal(new Set(Object.values(arms).map(x=>x.image)).size,3)
  return arms
}
function build(){
  const deck=read('six_deck.json')
  ok(deck.device_run===false&&deck.samples.length===12&&new Set(deck.seeds).size===12&&deck.seeds.length===12)
  const seeds=new Set(['fp4_inputs.json','twelve_inputs.json'].flatMap(k=>Object.values(read(k)).flatMap(x=>x.seeds)))
  const known=new Set()
  for(let i=0;i<12;i++){
    const s=deck.seeds[i],a=deck.samples[i]
    ok(typeof s==='string'&&BigInt(s)>=2n**63n&&BigInt(s)<2n**64n&&!seeds.has(s))
    ok(a.words===W&&a.rounds===(i?32768:1)&&a.errors===0&&a.input_sha256.length===2)
    for(const h of [a.output_sha256,...a.input_sha256]){
      ok(/^[0-9a-f]{64}$/.test(h)&&!known.has(h));known.add(h)
    }
  }
  const id=sha(encode(deck))
  const order=names.map(k=>[sha(version+'/'+id+'/'+k),k]).sort().map(x=>x[1])
  const seq=order.map(k=>['layout',0,-1,k,1])
  for(let i=9;i>=0;i--)seq.push(['warmup',1,-1,order[i],1])
  for(let k=0;k<10;k++){
    for(let j=-1;j<20;j++){
      const side=j<0?-1:Number(j>=10)
      const rank=j<0?0:(side?19-j:j)
      const jump=rank%2?(rank+1)/2:-rank/2
      for(const [a,off] of [[1,2],[2,6],[3,9]])seq.push(['lead'+a,k+2,side,order[(k+off)%10],4])
      seq.push([j<0?'bridge':'probe',k+2,side,order[(k+jump+10)%10],4])
    }
  }
  const hits=names.map(()=>names.map(()=>0)),places=names.map(()=>new Set())
  const history=Array.from({length:10},()=>new Set())
  let work=0,selected=0
  for(const [i,[phase,k,side,tag,n]] of seq.entries()){
    work+=n
    if(phase!=='probe')continue
    selected+=n
    const t=names.indexOf(tag)
    hits[t][names.indexOf(seq[i-4][3])]++
    const slots=(i-27-84*(k-2))/4
    places[t].add(slots);ok.equal(side,Number(slots>=10))
    const ref=seq.slice(i-3,i).flatMap(q=>Array(q[4]).fill(q[3]))
    ok.equal(ref.length,12)
    ok.deepEqual(ref,seq.slice(i-7,i-4).flatMap(q=>Array(q[4]).fill(q[3])))
    history[k-2].add(encode(ref))
    ok.equal(tag,seq[27+84*(k-2)+4*(19-slots)][3])
  }
  ok(hits.flat().every(x=>x===2)&&places.every(x=>x.size===20)&&history.every(x=>x.size===1))
  const source=Object.fromEntries(hashes.map(k=>[k,sha(file(k))]))
  const exposure={epochs:10,rows:seq.length,launches:work,full_launches:work-10,verified_words:work*W,
    scored_batches:selected/4,scored_launches:selected,probe_per_label:20,common_preceding_launches:12,
    previous_probe_or_bridge_per_pair:2,assignment:sha(encode(seq)),direct_threshold_ns:Number(4n*OPS/CUT)}
  const plan={schema:version,device_run:false,arms:geometry(),order,deck:id,exposure,goal_milli:Number(CUT),
    ops:Number(OPS),words:W,max_seconds:175,source}
  ok.equal(encode(plan),file('six_match.json').toString())
  return {plan,seq,id:sha(encode(plan))}
}
function clocks(d){
  const sensor=d.samples,cp=d.checkpoints
  ok(d.seen===true&&d.final_check===true&&d.after_release===true&&
    nonneg(d.end_ns)&&d.end_ns<175*NS&&sensor.length>=15&&cp.length===1735)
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
    const due=j<13||j>=1733||t-prev>=205000000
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
  const scored=d.rows.filter(r=>r.phase==='probe')
  const arms={},per_input_best={},paired={}
  const value=(q,name)=>name==='checked_ns'?q.checked_ns-q.include_start:q[name]
  for(const tag of names){
    const part=scored.filter(q=>q.tag===tag),total={},sides={}
    ok.equal(part.length,20)
    for(const key of axes){
      const samples=part.map(q=>value(q,key)),ns=sum(samples)
      total[key]={total_ns:ns,min_ns:Math.min(...samples),milli:Number(80n*OPS/BigInt(ns)),
        at_goal:samples.filter(t=>BigInt(t)*CUT<=4n*OPS).length}
      sides[key]=[0,1].map(s=>sum(part.filter(q=>q.side===s).map(r=>value(r,key))))
    }
    arms[tag]={total,sides,capacity:d.device_capacity[physical(tag)]}
  }
  for(const key of axes){
    const best=[]
    for(let i=2;i<=11;i++)for(let r=0;r<=1;r++){
      const group=scored.filter(q=>q.side===r&&q.index===i)
      ok.equal(group.length,10)
      best.push(Math.min(...group.map(q=>value(q,key))))
    }
    const ns=sum(best)
    per_input_best[key]={select_after_ns:ns,select_after_milli:Number(80n*OPS/BigInt(ns)),
      fastest_single_ns:Math.min(...best),count_at_goal:scored.filter(q=>BigInt(value(q,key))*CUT<=4n*OPS).length}
  }
  for(let j=0;j<names.length;j+=2){
    const tag=names[j+1];paired[tag]={}
    for(const key of axes){
      const diff=[]
      for(let k=2;k<=11;k++){
        let ns=0
        for(const r of scored)if(r.index===k){
          if(r.tag===names[j])ns+=value(r,key)
          if(r.tag===tag)ns-=value(r,key)
        }
        diff.push(ns)
      }
      paired[tag][key]={paired_ns:diff,faster:diff.filter(x=>x>0).length,slower:diff.filter(x=>x<0).length}
    }
  }
  return {arms,per_input_best,paired,observed_words:sum(d.rows.map(r=>r.words)),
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
  ok.equal(d.rows.length,860)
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
  const s=d.samples,l=s.findLastIndex(x=>x.sample_ns<=d.rows[20].include_start),r=s.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns)
  ok(0<=l&&l<r&&r<s.length)
  const max_gap_ns=evidence.gapBound(s.slice(l,r+1),s[r].sample_ns)
  const elapsed_energy_ns_x2=s[r].e0_ns+s[r].e1_ns-s[l].e0_ns-s[l].e1_ns,energy_mJ=s[r].delta_mJ-s[l].delta_mJ
  ok(energy_mJ>0&&elapsed_energy_ns_x2>0)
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
    for(const [object,k,v] of [[sample,'complete',false],[sample,'plan','bad'],[sample.rows[31],'tag','q0_bad'],
      [sample.rows[50],'errors',1],[sample.rows[700],'event_ns',1e9],[sample.rows[820],'words',1],
      [sample.device_capacity,'h64',17],[sample.samples[0],'C',60],[sample.samples[35],'enforced',401],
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
