'use strict'
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict'),zip=require('node:zlib')
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r146'))?'..':'../release')
const parent=require(root+'/r146/check146.cjs'),origin=require(root+'/r124/check124.cjs')
const clocks=require(root+'/r143/timeline143.cjs'),old=require(root+'/r107/check107.cjs')
const {sha,enc,same,fields}=require(root+'/r107/stream107.cjs')
const read=(...s)=>fs.readFileSync(path.join(...s))
const local=n=>read(__dirname,n)
function policy(){
 const folder=root+'/r146',man=read(folder,'SHA256SUMS')
 const digest='41c495a753dc2dad8857f4ef212fae9bb75d9256f162a6e9c5b84e9cf4d1b8be'
 a.equal(sha(man),digest)
 for(const row of String(man).trim().split(/\r?\n/)){
    const [h,f]=row.split('  ');a.equal(path.basename(f),f);a.equal(sha(read(folder,f)),h)
 }
 const files=Object.fromEntries(['base147.py','queue147.py','run147.py'].map(k=>[k,sha(local(k))]))
 const spec={version:147,parent:digest,reference:parent.policy(),policy:origin.policy(),body:parent.marker(),files,
        shared:['R115-pilot.lock','R115-duration.lock'],first:[106,101,113,96,93],rate:1,pad_ps:2000000}
 const prior=String(read(root,'r124/queue124.py')),start=prior.indexOf('    def launch',prior.indexOf('class Device'))
 const want=prior.slice(start,prior.indexOf('def segment',start)).replace('0x70','marker.TOKEN')
 const next=String(local('queue147.py'))
 a.equal(next.slice(next.indexOf('    def launch'),next.indexOf('def verify()')),want)
 const b=local('policy147.json');a.equal(String(b),enc(spec)+'\n')
 return sha(b)
}
function more(blob){
 const d=JSON.parse(zip.gunzipSync(blob))
 let events=0,largest_ns=0
 for(const row of d.segment.rows){
    const q=row.slice(8)
    a.equal(q.length,6)
    events+=q.length
    for(const n of q)clocks.value(n)
    largest_ns=Math.max(largest_ns,Math.abs(q[5]-q.slice(0,5).reduce((a,b)=>a+b)))
 }
 a(largest_ns<=6000)
 return {events,largest_ns}
}
function trials(key,files){
 const [label,k,commands,rows]=JSON.parse(fs.readFileSync(0,'utf8'))
 a.equal(label,'host checks only');a.equal(k,key)
 const expected=[]
 function add(v,jobs,desc){
    const launches=v.args.length*jobs,copies=(desc?.copies??0)*jobs
    expected.push([v.study,v.tag,desc?.label??null,jobs,launches,copies,(desc?.bytes??0)*jobs,jobs*9+launches+copies])
 }
 for(const p of old.programs())add(p,12)
 for(const t of ['tap0','tap1','tap3','tap6'])add(old.identity(106,'c31'),360,origin.describe(t))
 const canonical=v=>v.map(enc).sort()
 a.deepEqual(canonical(commands),canonical(expected))
 const totals=[3,4,5,6,7].map(i=>commands.reduce((s,v)=>s+v[i],0))
 if(!files.length){a.equal(rows.length,0);console.log('Call trace totals',totals);return}
 a.equal(files.length,2)
 const decks=files.map(x=>fs.readFileSync(x))
 a.equal(rows.length,4)
 const seen=new Set()
 let bytes=0,words=0
 for(const [i,[raw,out]] of rows.entries()){
    const b=Buffer.from(raw,'base64')
    a.deepEqual(more(b),{events:384,largest_ns:0})
    const r=origin.verify(b,decks,null,key,null)
    same(r,out)
    a.equal(r.prefix.label,['tap0','tap1','tap3','tap6'][i])
    bytes+=r.prefix.checked_bytes;words+=r.words;seen.add(r.record)
 }
 a.equal(seen.size,1);a.equal(bytes,10947133440);a.equal(words,1069547520)
 console.log('CPU trace totals',totals,'words',words,'intermediate bytes',bytes)
}
function campaign(key,argv){
 a([6,8].includes(argv.length))
 const [x,y,output,main,split,profile,tile,tileProfile]=argv
 const decks=[x,y].map(k=>fs.readFileSync(k))
 const confirm=require(root+'/r142/check142.cjs')
 const answer=JSON.parse(fs.readFileSync(0,'utf8'))
 fields(answer,'checks decision links pilot duration clocks')
 const inputs={},links={profiles:[]}
 function previous(file,k){
    const b=fs.readFileSync(file),d=JSON.parse(b)
    a.equal(b.at(-1),10);a.equal(d.prior.family,k);confirm.check(d,'local review')
    links.profiles.push(sha(b.subarray(0,-1)))
    return d.prior.legacy
 }
 const src=previous(profile,134)
 const order=src.records.map(v=>v.stage)
 a.deepEqual(order,[105,116,106,'basis','partial','trial',113].slice(0,order.length))
 a([3,6,7].includes(order.length))
 for(const r of src.records){
    const k=r.stage,normal=typeof k==='number'
    const here=normal?main:split,name=normal?'stage'+k:k
    const body=read(here,name+'.json.gz')
    a.deepEqual([sha(body),sha(read(here,name+'.evidence.json.gz'))],r.pair)
    if(normal)links[k]=r.pair
    if(k===106||k===113||k==='trial')inputs[normal?k:101]=body
 }
 let who=order.at(-1)
 if(who==='trial')who=101
 if(tile){
    a.equal(order.length,7)
    const timeline=previous(tileProfile,139),proof=JSON.parse(read(tile,'stages139.json'))
    who=proof.selected_stage
    a([96,93].includes(who))
    a.deepEqual(timeline,proof.records.slice(1).map(s=>s.slice(0,4)))
    a.deepEqual(proof.order,who===96?[97,96]:[97,96,83,'matched','drawn'])
    const b=proof.records.map(([k,h,m])=>{
       const bytes=read(tile,k+'.json.gz')
       a.equal(sha(bytes),h);a.equal(sha(read(tile,k+'.meta.json.gz')),m)
       return bytes
    })
    inputs[97]=b[0];inputs[96]=b[1]
    if(who===93)inputs[93]=b.slice(2)
 }
 a.deepEqual(links,answer.links)
 const decision=origin.assess(inputs,answer.checks)
 a.deepEqual(decision,answer.decision)
 a.equal(decision.selected.rank[3],who)
 const shots=[]
 function replay(mode,prior){
    const blob=read(output,mode+'147.json.gz')
    const result=origin.verify(blob,decks,decision,key,prior)
    a.equal(result.mode,mode);a.equal(result.kind,'device');a.deepEqual(result.screens,links)
    same(result,answer[mode]);shots.push(more(blob));return result
 }
 const pilot=replay('pilot',null)
 const long=pilot.qualified?replay('duration',pilot):null
 if(!long){shots.push(null);a.equal(answer.duration,null)}
 a.deepEqual(shots,answer.clocks)
 console.log('R147 pilot',pilot.wall_TOPS,pilot.qualified,'duration',long?.wall_TOPS,long?.duration_pass,long?.all_1800s)
}
if(require.main===module){
 const [mode,...args]=process.argv.slice(2)
 const key=policy()
 if(mode==='--test')trials(key,args)
 else if(mode==='--review')campaign(key,args)
 else {a.equal(mode,'--verify');a.equal(args.length,0);console.log('R147',key)}
}
module.exports={policy,more}
