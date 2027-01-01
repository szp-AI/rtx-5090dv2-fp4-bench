'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),p=require('node:path'),crypto=require('node:crypto')
const {owner,verify}=require('./warp12_geometry.cjs')
const hash=data=>crypto.createHash('sha256').update(data).digest('hex')
function plan(){
 const words=verify().words
 const route=Buffer.alloc(8*32640)
 let at=0
 const changed=[]
 for(const kind of ['sum','peak']){
  const bins=Array.from({length:2720},()=>[])
  for(let p=0;p<510;p++)for(let r=0;r<8;r++)for(let c=0;c<8;c++){
    const [w,j]=owner(kind,p,r,c)
    bins[w].push({p,r,c,j})
  }
  let copies=0
  for(const bin of bins){
    a.equal(bin.length,12)
    for(const item of bin){
      const group=bin.filter(v=>v.p===item.p)
      item.row=item.r-Math.min(...group.map(v=>v.r))
      item.col=item.c-Math.min(...group.map(v=>v.c))
      if(item.row>0)copies++
    }
  }
  changed.push(copies*128)
  for(const isColumn of [false,true]){
    for(const bin of bins){
      bin.sort(isColumn?((x,y)=>x.col-y.col||x.row-y.row||y.p-x.p):((x,y)=>y.p-x.p||x.r-y.r||x.c-y.c))
      for(const [i,v] of bin.entries()){
        if(!isColumn)a.equal(v.j,i)
        route.writeUInt16LE(v.p*64+v.r*8+v.c,at)
        at+=2
      }
    }
  }
 }
 a.equal(at,route.length)
 a.deepEqual(changed,[2611200,2480640])
 const rows=[]
 for(let tag=0;tag<8;tag++)for(const t of [64,128])for(const n of [1,32768])rows.push([tag,t,n,0,0,0])
 for(let d=0;d<2;d++)for(const n of [1,32768])for(let tag=0;tag<8;tag++){
   const faults=n===1?[0]:[0,1,2]
   for(const f of faults)for(const t of [64,128]){
     const bad=f===1?changed[tag>>2]*(tag%2):f===2?words*d:0
     rows.push([tag,t,n,f,bad,bad])
   }
 }
 return {words,route,rows}
}
function checks(verifyFiles){
 const {words,route,rows}=plan()
 const pub=fs.existsSync(p.join(__dirname,'basis_host.in'))?__dirname:p.join(__dirname,'..','public')
 const fixtures=fs.readFileSync(p.join(pub,'scale_bytes.json'))
 if(verifyFiles.length){
   a.equal(verifyFiles.length,4)
   const [folder,table,log,source]=verifyFiles
   a(fs.readFileSync(table).equals(route))
   const lines=fs.readFileSync(log,'ascii').trim().split(/\r?\n/)
   a.equal(lines.pop(),'HOST ONLY PASS')
   a.deepEqual(lines.map(s=>s.split(' ').map(Number)),rows)
   for(const [i,r] of JSON.parse(fixtures).sets.entries()){
     const set=p.join(folder,'set'+i)
     a.equal(hash(fs.readFileSync(set+'.bin')),r.input)
     for(const [n,h]of Object.entries(r.outputs))a.equal(hash(fs.readFileSync(set+'-'+n+'.f32')),h)
   }
   a(fs.statSync(source).isFile())
 }
 const blind=f=>rows.filter(x=>x[3]===f&&!x[4]).length
 const out={template:hash(fs.readFileSync(p.join(pub,'basis_host.in'))),
  fixtures:hash(fixtures),route:hash(route),log:hash(JSON.stringify(rows)),
  route_words:words*32,address_calls:words*32/2,bad_launches:224,
  reference_words:rows.slice(32).filter(x=>x[3]===0).length*words,
  deliberate_errors:rows.reduce((s,x)=>s+x[4],0),no_dup_controls:blind(1),
  blind_controls:blind(2),rows:rows.length}
 if(verifyFiles.length)out.host=hash(fs.readFileSync(verifyFiles[3]))
 return out
}
if(require.main===module)console.log('CPU input and output route checks',checks(process.argv.slice(2)))
module.exports={checks,plan}
