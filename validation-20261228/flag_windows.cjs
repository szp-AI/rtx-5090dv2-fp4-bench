'use strict'
const fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path')
const assert=require('node:assert/strict'),sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const load=n=>JSON.parse(fs.readFileSync(path.join(__dirname,n+'.json')))
const ns=1e9
function scan(rows,samples,elapsed,widths){
  let runs=[],t=0,initial=0,n=0
  for(const s of samples){
    if(!s[2]){t++;if(!n)initial++}
    else{if(t)runs.push(t);t=0;n++}
  }
  if(t)runs.push(t)
  runs.sort((a,b)=>b-a)
  const groups=[]
  for(const width of widths){
    let before=-1,after=0,l=0,r=0,c=0,d=0
    const seq={clear:[],set:[],mixed:[]},counts={clear:0,set:0,mixed:0,uncovered:0}
    for(let a=0,b=width*ns;b<=elapsed;a+=ns,b+=ns){
      while(before+1<samples.length&&samples[before+1][1]<=a)before++
      while(after<samples.length&&samples[after][0]<b)after++
      if(before<0||after===samples.length){counts.uncovered++;continue}
      const q=samples.slice(before,after+1)
      const label=q.every(x=>x[2])?'set':q.every(x=>!x[2])?'clear':'mixed'
      ++counts[label]
      while(l<rows.length&&rows[l][0]<a)l++
      while(r<rows.length&&rows[r][1]<=b)r++
      while(c<rows.length&&rows[c][2]<=a)c++
      while(d<rows.length&&rows[d][2]<=b)d++
      assert.ok(l<r)
      let total=0
      for(let i=l;i<r;i++)total+=rows[i][3]
      seq[label].push({n:d-c,count:r-l,time:total,clock:q.map(z=>z[3]),temp:q.map(z=>z[4])})
    }
    const dist=(v,sorter)=>{const q=v.sort(sorter);return [q[0],q[(q.length-1)>>1],q.at(-1)]}
    const data={}
    for(const [k,v] of Object.entries(seq)){
      if(!v.length){data[k]=null;continue}
      const range=x=>v.reduce(([a,b],s)=>[Math.min(a,...s[x]),Math.max(b,...s[x])],[Infinity,-Infinity])
      data[k]={completions:dist(v.map(z=>z.n),(x,y)=>x-y),
        event_counts:dist(v.map(z=>[z.count,z.time]),([a,b],[c,d])=>Number(BigInt(a)*BigInt(d)-BigInt(c)*BigInt(b))),
        mhz:range('clock'),thermal:range('temp')}
    }
    groups.push({width,counts,data})
  }
  return {readings:samples.length,set_count:n,initial_clear:initial,clear_runs:runs,windows:groups}
}
function verify(folder,preview){
  const r=load('gpu_run')
  const raw=(label,hash)=>{
    const b=zlib.gunzipSync(fs.readFileSync(path.join(folder,label+'.json.gz')))
    assert.equal(sha(b),hash)
    return JSON.parse(b)
  }
  const d=raw('run',r.artifact),rows=raw('times',r.times)
  const samples=d.samples.map(s=>[s.start_ns-d.origin_ns,s.sample_ns-d.origin_ns,(s.flags>>>2)&1,s.clock,s.C])
    .filter(y=>y[0]>=0&&y[1]<=r.elapsed_ns)
  const report=scan(rows.map(v=>[v[1],v[4],v[6],v[8]]),samples,r.elapsed_ns,[10,20,30])
  if(!preview)assert.deepEqual({schema:'FP4/sampled-states/1',source:r.artifact,report,causal_effect:null},load('flag_windows'))
  for(const w of report.windows){
    console.log(w.width,w.counts)
    for(const k of ['clear','set'])if(w.data[k]){
      const x=w.data[k]
      console.log(k,x.completions.map(v=>(v*70.09386627072/w.width).toFixed(2)),x.event_counts.map(([n,t])=>(n*70093866270.72/t).toFixed(2)),x.mhz,x.thermal)
    }
  }
  console.log('Readings',report.readings,report.set_count,report.clear_runs)
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'))
    for(const [a,b,c,d,e] of cases)assert.deepEqual(scan(a,b,c,d),e)
    console.log('Matched synthetic windows',cases.length)
  }else verify(process.argv[2],process.argv.includes('--preview'))
}
module.exports={scan}

