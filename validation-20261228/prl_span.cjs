'use strict'
// Every complete second boundary. Monotone maximum of the future excess work.
const fs=require('node:fs'),assert=require('node:assert/strict'),zlib=require('node:zlib')
const path=require('node:path'),crypto=require('node:crypto')
const widths=[60,300,600,900,1200,1800,2700,3600,7200,21600,86400]
function summary(t,s,span=widths){
  // Divide both sides by 65536. Each product stays below 2^53 even before subtraction.
  const share=2**37,rate=5**14
  assert.ok(Number.isSafeInteger(t.length*share)&&Number.isSafeInteger(rate*s)&&s>=1)
  const c=new Uint32Array(s+1),hi=new Float64Array(s+1)
  for(const x of t){assert.ok(Number.isInteger(x)&&x>=1&&x<=s);c[x]++}
  for(let x=1;x<=s;x++)c[x]+=c[x-1]
  const score=x=>share*c[x]-rate*x
  hi[s]=score(s)
  for(let i=s-1;i>=0;i--)hi[i]=Math.max(hi[i+1],score(i))
  let longest=0
  for(let left=0;left+longest<s;left++){
    while(left+longest<s&&hi[left+longest+1]>=score(left))longest++
  }
  const rows=[]
  for(const w of [...new Set([...span,longest,longest+1])].sort((a,b)=>a-b)){
    if(w<1||w>s)continue
    const target=Math.ceil((w*rate)/share)
    let hits=0,peak=0
    for(let right=w;right<=s;right++){
      const n=c[right]-c[right-w]
      if(n>=target)hits++
      if(n>peak)peak=n
    }
    rows.push([w,target,s-w+1,hits,peak])
  }
  return {credits:t.length,seconds:s,longest,rows}
}
function build(parts,days){
  const l=parts[0].reports[0][0],u=parts.at(-1).reports.at(-1)[0]
  const a=JSON.parse(days).plan.fixed
  const queues={confirmed:[],accepted:[],all_replies:[]}
  for(const p of parts){
    let m=p.reports.at(-1)?.[2]??0
    for(const [t,label] of p.outcomes){
      if(label==='ok'){
        queues.accepted.push(t)
        if(m>0){queues.confirmed.push(t);m--}
      }else if(!['stale','invalid'].includes(label))continue
      queues.all_replies.push(t)
    }
    assert.equal(m,0)
  }
  const scopes={}
  for(const [name,start,end] of [['fixed',a,a+86400],['history',l,u]]){
    scopes[name]={}
    for(const [k,v] of Object.entries(queues)){
      scopes[name][k]=summary(v.filter(t=>t>start&&t<=end).map(t=>t-start),end-start)
    }
  }
  return {schema:'longest-prl-target-interval/1',work:2**53,goal:400*10**12,
    source:crypto.createHash('sha256').update(days).digest('hex'),
    columns:['width_s','required','windows','hits','max_count'],scopes}
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'))
    for(const [t,s,v,expected] of cases)assert.deepEqual(summary(t,s,v),expected)
    console.log('Longest interval fixtures',cases.length)
  }else{
    const src=JSON.parse(zlib.gunzipSync(fs.readFileSync(process.argv[2])))
    const d=build(src.parts,fs.readFileSync(path.join(__dirname,'production_days.json')))
    if(process.argv[3]!=='--preview')assert.deepEqual(d,JSON.parse(fs.readFileSync(path.join(__dirname,'prl_span.json'))))
    for(const [k,g] of Object.entries(d.scopes)){
      for(const [v,x] of Object.entries(g))console.log(k,v,x.longest,x.rows.find(r=>r[0]===x.longest))
      console.log('confirmed',JSON.stringify(g.confirmed.rows))
    }
  }
}
module.exports={summary,build}

