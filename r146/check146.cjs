'use strict'
// Independent byte coverage, bindings to declared predecessors, and two-stream replays.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict'),zip=require('node:zlib')
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r145'))?'..':'../release')
const check=require(root+'/r145/check145.cjs')
const {sha,enc,same,fields}=check.old
const read=(...k)=>fs.readFileSync(path.join(...k))
const unpack=b=>JSON.parse(zip.gunzipSync(b))
const order=[105,116,106,'basis','partial','trial',113]
function marker(){
 const manifest=read(root,'r114/domain114.json'),domain=sha(manifest)
 a.equal(domain,'434f5f885c0219564c3bbd1877959860590328be42b261cc4f89b12ab5544749')
 const d=JSON.parse(manifest)
 const fp=x=>{const w=Buffer.alloc(4);w.writeFloatLE(x);return w}
 function series(v){
    const w=v.slice()
    for(let i=1;i<64;i*=2)for(let j=0;j<64;j+=2*i)for(let k=0;k<i;k++){
       const x=w[j+k],y=w[j+k+i];w[j+k]=x+y;w[j+k+i]=x-y
    }
    return w
 }
 const tables=d.inputs.map(row=>row.weights.flatMap(series))
 const all=[...new Set(tables.flatMap(row=>row.flatMap(x=>[x,-x])))].sort((x,y)=>x-y)
 a.deepEqual(all.map(v=>v*16384),d.possible_final)
 const marker=123,replaced=112
 const residual=Buffer.alloc(4,marker).readFloatLE()
 a(Number.isFinite(residual)&&residual>1e30)
 const positions=[]
 for(const n of all){
    const x=n*16384
    a.notEqual(Math.fround(residual+x),x)
    for(let j=1;j<=31;j++)a(!fp(n*4*Math.floor(j*4096/31)).includes(marker))
    fp(x).forEach((v,j)=>{if(v===replaced)positions.push([x,j])})
 }
 function counts(c){
    return tables.map(xs=>xs.reduce((s,v)=>{
      const n=u=>fp(16384*u).filter(b=>b===c).length
      a.equal(n(v),n(-v));return s+n(v)*64*510
    },0))
 }
 const old_per_result=counts(replaced),new_per_result=counts(marker)
 a.deepEqual([old_per_result,new_per_result],[[261120,228480],[0,0]])
 return {domain,marker,replaced,positions,old_per_result,new_per_result,old_pilot:old_per_result.reduce((x,y)=>x+y)*1024,
   values:all.length,finite_offset_cases:all.length}
}
function policy(){
 const parents={114:'13f9cefd7e71b4c51c81faa479d92ce2f7dd01aa6014eeccabaccd7edeea93e5',142:'3cda67745ec5297223c97183c92fbf749d0fb320caddea2e83e602c8afdfccf4',145:'3db7a9c3557f1e9f533c2a351b7206fc168b9a303d0222295e28661696956695'}
 for(const [k,digest] of Object.entries(parents)){
    const folder=path.join(root,'r'+k),raw=read(folder,'SHA256SUMS')
    a.equal(sha(raw),digest)
    for(const row of String(raw).trim().split(/\r?\n/)){
       const [h,f]=row.split('  ');a.equal(path.basename(f),f);a.equal(sha(read(folder,f)),h)
    }
 }
 const files=Object.fromEntries(['base146.py','marker146.py','inside146.py','driver146.py','run146.py'].map(name=>[name,sha(read(__dirname,name))]))
 const want={version:146,parents,queue:check.policy(),order,shared:['R115-pilot.lock','R115-duration.lock'],
    packet:['high','q0','high','high'],streams:[0,1,0,0],body:marker(),device_guard:[150,105],joint_slots:2,files}
 const data=read(__dirname,'policy146.json')
 a.equal(String(data),enc(want)+'\n')
 return sha(data)
}
function rehearsal(decks){
 const [name,rows]=JSON.parse(fs.readFileSync(0,'utf8'))
 a.equal(name,'host memory only')
 a.deepEqual(rows.map(x=>x[0]),['a60','a69','xv32O3'])
 const ids=new Set()
 for(const [tag,miss,calls,payload,want] of rows){
    const blob=Buffer.from(payload,'base64')
    a.equal(blob.toString('base64'),payload)
    a.equal(miss,64)
    const report=check.verify(blob,decks,null,sha('host-only'))
    same(report,want)
    a.deepEqual([report.kind,report.shots,report.ready],['host',64,false])
    a.deepEqual([calls.cuEventElapsedTime,calls.cuEventRecord,calls.cuStreamWaitEvent,calls.cuLaunchKernel,
      calls.cuMemcpyDtoHAsync_v2,calls.cuMemsetD8Async],[656,416,208,64,128,192])
    ids.add(report.record)
 }
 a.equal(ids.size,1)
 console.log('Host only: 192 submissions, 802160640 FP32 words, 192 single-byte omissions caught.')
}
function campaign(decks,output,first,second,dual){
 const profiles=require(root+'/r142/check142.cjs'),bench=require(root+'/r144/check144.cjs')
 const answer=JSON.parse(fs.readFileSync(0,'utf8'))
 fields(answer,'selection commitments pilot duration')
 const evidence=answer.commitments
 fields(evidence,'profiles standard witness inside dual summary')
 const [main,tiles]=[first,second].map((filename,i)=>{
   const blob=fs.readFileSync(filename)
   a.equal(blob.at(-1),10);a.equal(sha(blob.subarray(0,-1)),evidence.profiles[i])
   const obj=JSON.parse(blob)
   a.equal(obj.prior.family,[134,139][i]);profiles.check(obj,'local review')
   return obj.prior.legacy
 })
 a.deepEqual(main.records.map(x=>x.stage),order)
 const mainRecords=main.records.filter(x=>[106,113,'trial'].includes(x.stage))
 a(mainRecords.every(x=>x.usable===true))
 const raw=read(dual,'dual144.json.gz'),d=unpack(raw)
 const result={...bench.replay(d),raw:sha(raw)}
 const summary=read(dual,'summary144.json')
 a.deepEqual(JSON.parse(summary),result);a.equal(sha(summary),evidence.summary)
 a.equal(sha(raw),evidence.dual)
 a.deepEqual(d.witness,evidence.witness)
 a.deepEqual(require('./inside146.cjs').verify(d.rows),evidence.inside)
 a.deepEqual(tiles.map(q=>q.slice(0,3)),d.witness.links.slice(1))
 const standard=Object.fromEntries(mainRecords.map(x=>[x.stage==='trial'?101:x.stage,x.pair[0]]))
 for(const [k,h] of d.witness.links.slice(0,2))standard[k]=h
 if(d.witness.links.at(-1)[0]==='drawn')standard[93]=d.witness.links.slice(2).map(x=>x[1])
 a.deepEqual(standard,evidence.standard)
 a(result.score.eligible&&result.score.admissible&&result.health.valid)
 const name=result.score.candidate,caps=d.device_capacity
 const selection={evidence:sha(enc(evidence)),profile:check.profile(name,{q0:caps.q0,[name]:caps[name]})}
 a.deepEqual(selection,answer.selection)
 const key=policy()
 const pilot=check.verify(read(output,'pilot146.json.gz'),decks,selection,key)
 same(pilot,answer.pilot)
 const long=pilot.qualified?check.verify(read(output,'duration146.json.gz'),decks,selection,key,pilot):null
 same(long,answer.duration)
 console.log('Pilot',pilot.shots,pilot.wall_TOPS,pilot.qualified,'Duration',long?.wall_TOPS,long?.duration_pass,long?.all_1800s)
}
if(require.main===module){
 const [action,x,y,...paths]=process.argv.slice(2)
 if(action==='--verify'){
    a.equal(process.argv.length,3);console.log('R146',policy())
 }else{
    const decks=[x,y].map(x=>fs.readFileSync(x))
    if(action==='--memory'){a.equal(paths.length,0);policy();rehearsal(decks)}
    else{a.equal(action,'--review');a.equal(paths.length,4);campaign(decks,...paths)}
 }
}
module.exports={marker,policy}
