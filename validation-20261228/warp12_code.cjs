'use strict'
// Independent two-lap scoreboard. Compare the most recent physical writer
// and the most recent update of a given (A,B) pair at every consumer.
const a=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib'),path=require('node:path'),crypto=require('node:crypto')
const host=require('./warp12_host.cjs')
const shape=require('./warp12_geometry.cjs')
const read=f=>fs.readFileSync(path.join(__dirname,f))
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const op='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X'
const pad='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
function specs(kind){
 // Derive the warp sets from panel ownership, independently of the generator.
 const cells=Array.from({length:2720},()=>({}))
 for(let f=0;f<32640;f++){
   const p=f>>6,r=(f>>3)%8,c=f%8
   const [w]=shape.owner(kind,p,r,c)
   const g=cells[w][p]??={a:new Set(),b:new Set(),n:0}
   g.a.add(r);g.b.add(c);g.n++
 }
 const bands=[]
 for(const v of cells){
   const parts=Object.values(v)
   for(const r of parts)a.equal(r.n,r.a.size*r.b.size)
   const A=parts.reduce((s,g)=>s+g.a.size,0),B=parts.reduce((s,g)=>s+g.b.size,0)
   const sizes=parts.map(g=>g.a.size+'x'+g.b.size).sort()
   const copies=parts.flatMap(g=>[0x7654,0x7250,0x3610].slice(0,g.a.size-1)).sort()
   if(!bands.length||bands.at(-1).sizes.join()!=sizes.join())
     bands.push({sizes,copies,A,B,P:parts.length,n:0})
   bands.at(-1).n++
 }
 for(const x of bands)a.equal(x.n%4,0)
 return bands
}
function vector(f){
 const t=f.match(/^R(\d+)$/)
 a(t);return +t[1]
}
function scoreboard(rows,limit,u,box,mov){
 const acc=new Map(),last=new Map(),count=new Map(),physical=new Map(),deltas=[],pd=[]
 const operands=new Map(),scale=new Map(),edges=new Map()
 const used=new Set(),outs=new Set(),vec=new Set()
 let renamed=0
 a.equal(rows.length,12*u)
 for(let j=0;j<rows.length*2;j++){
    const v=rows[j%rows.length]
    a.equal(v.length,8);a.equal(v[6],'URZ');a.equal(v[7],'0x0')
    const [D,A,B,C,M,S]=v.slice(0,6).map(vector)
    const label=A+':'+B
    if(j<rows.length){
      for(const k of [A,B,C,D])a(k%4===0&&k+3<limit)
      a(M%2===0&&M+1<limit&&S<limit)
      for(let k=0;k<4;k++){
        used.add(A+k);used.add(B+k);vec.add(A+k);vec.add(B+k)
        outs.add(D+k);outs.add(C+k)
      }
      used.add(M);used.add(M+1);used.add(S)
      count.set(label,(count.get(label)??0)+1)
      if(!operands.has(A)){operands.set(A,M);edges.set(A,new Set())}
      if(!scale.has(B))scale.set(B,S)
      edges.get(A).add(B)
      a.equal(operands.get(A),M);a.equal(scale.get(B),S)
      if(D!==C)renamed++
    }else{
      const prev=last.get(label)
      a.equal(acc.get(C),prev)
      a(prev<j&&j-prev<=rows.length)
      deltas.push(j-prev)
      pd.push(j-physical.get(D))
    }
    acc.set(D,j);last.set(label,j);physical.set(D,j)
 }
 a.equal(count.size,12);a([...count.values()].every(x=>x===u))
 a.equal(operands.size,box.A);a.equal(new Set(operands.values()).size,box.A)
 a.equal(scale.size,box.B);a.equal(new Set(scale.values()).size,box.P)
 for(const x of operands.keys())a(!scale.has(x))
 for(const n of outs)a(!used.has(n))
 for(const n of mov)a(!outs.has(n)&&!vec.has(n))
 const blocks=new Map()
 for(const t of edges.values()){
   const key=[...t].sort().join('/')
   blocks.set(key,(blocks.get(key)??0)+1)
 }
 a.deepEqual([...blocks].map(([s,n])=>n+'x'+s.split('/').length).sort(),box.sizes)
 const limits=x=>[Math.min(...x),Math.max(...x)]
 return {renamed,logical_range:limits(deltas),physical_range:limits(pd),distinct_destinations:physical.size}
}
function decode(asm,meta){
 const code=[],data=[],prefix=[]
 a(asm.includes('code for sm_120a')&&asm.match(/Function : orbit/g).length===1)
 for(const s of asm.split('\n')){
   const m=s.match(/^\s*\/\*([\da-f]+)\*\/\s+(.+?)\s*;/)
   if(m){
     a.equal(parseInt(m[1],16),16*code.length)
     code.push(m[2].trim())
   }
   const t=s.match(/\/\* 0x([\da-f]{16}) \*\//)
   if(t)data.push(Buffer.from(t[1],'hex').reverse())
 }
 a.equal(data.length,2*code.length);a.equal(sha(Buffer.concat(data)),meta.text)
 for(const [i,s]of code.entries()){
   const m=s.match(/^BRA\.U UP0, 0x([\da-f]+)$/)
   if(m){
     const l=parseInt(m[1],16)/16
     if(l<i)prefix.push([l,i+1])
   }
   a(!/WARPSYNC|BAR\.SYNC/.test(s))
 }
 return {code,prefix}
}
function entry(cache,boxes,dup,u){
 const [m,asm]=cache
 for(const k of ['stack','spillin','spillout'])a.equal(m[k],0)
 const {code,prefix}=decode(asm,m)
 a.equal(prefix.length,boxes.length)
 a.equal(code.filter(q=>q.includes('STG.')).length,48*boxes.length)
 a.equal(code.filter(q=>q.includes('OMMA.')).length,(24+12*u)*boxes.length)
 const paths=prefix.map(([l,h],j)=>{
    const head=code.slice(j?prefix[j-1][1]:0,l),loop=code.slice(l,h)
    const t=boxes[j]
    a.equal(head.filter(q=>q==='UMOV UR4, URZ').length,1)
    const read=head.filter(q=>q.includes('LDG.'))
    const loads=[read.filter(q=>q.startsWith('LDG.E.128.CONSTANT ')).length,read.filter(q=>q.startsWith('LDG.E.CONSTANT ')).length]
    a.equal(read.length,loads[0]+loads[1]);a.deepEqual(loads,[t.A+t.B,t.A+t.P])
    const copies=head.filter(x=>x.startsWith('PRMT ')).map(s=>{
       const v=s.replaceAll('.reuse','').split(', ');a.equal(v[1],v[3])
       const n=Number(v[2]);a.equal(n&0xbbbb,0x3210);return n
    }).sort()
    a.deepEqual(copies,dup?t.copies:[])
    const short=head.filter(q=>q.startsWith(op+' '))
    a.equal(short.length,24);a.equal(short.filter(s=>s.split(', ')[3]==='RZ').length,12)
    const instructions=loop.length,body=sha(JSON.stringify(loop)),pads=loop.filter(s=>s===pad).length
    const mov=loop.filter(s=>s.startsWith('MOV ')).map(s=>vector(s.split(' ')[1].slice(0,-1)))
    a.equal(mov.length,dup?0:t.copies.length)
    const control=loop.filter(s=>s!==pad&&!s.startsWith(op+' ')&&!s.startsWith('MOV '))
    a.deepEqual(control,['UIADD3 UR4, UPT, UPT, UR4, 0x'+u.toString(16)+', URZ',
       'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT','BRA.U UP0, 0x'+(l*16).toString(16)])
    const reuse=Array(8).fill(0)
    const rows=loop.filter(s=>s.startsWith(op+' ')).map(q=>q.slice(op.length+1).split(', ').map((r,j)=>{
       if(r.endsWith('.reuse'))reuse[j]++
       return r.replace('.reuse','')
    }))
    const result=scoreboard(rows,m.reg,u,t,mov)
    return {...result,loads,body,instructions,pads,moves:mov.length,warps:t.n,copies:copies.length,reuse}
 })
 const {reg,image,text,ptx,source}=m
 return {reg,image,text,ptx,source,paths,length:code.length}
}
function verify(args){
 a([0,5].includes(args.length))
 const doc=JSON.parse(read('warp12_code.json'))
 const {words,operations}=shape.verify()
 a.equal(doc.schema,'warp12-code-1');a.equal(doc.gpu,null)
 a.equal(doc.words,words);a.equal(doc.ops,operations)
 a.equal(doc.geometry,sha(read('warp12_geometry.json')))
 let raw
 if(args.length){
   const bytes=z.gunzipSync(fs.readFileSync(args[0]))
   a.equal(sha(bytes),doc.cache)
   raw=JSON.parse(bytes)
   a.deepEqual(Object.keys(raw),Object.keys(doc.images))
 }
 const cpu=host.checks(args.slice(1))
 if(args.length)a.deepEqual(cpu,doc.host)
 else a.deepEqual({...cpu,host:doc.host.host},doc.host)
 const distinct=new Set()
 let moved=0,renaming=0,loops=0,wide=0,staticCount=0
 a.equal(Object.keys(doc.images).length,32)
 for(const k of ['sum','peak']){
   const boxes=specs(k)
   for(const order of ['row','col'])for(const dup of [0,1])for(const u of [8,16,32,64]){
     const key=[k,order,'d'+dup,'u'+u].join('_')
     const record=doc.images[key]
     if(raw)a.deepEqual(entry(raw[key],boxes,!!dup,u),record)
     a.equal(record.reg,(k==='sum'?116:114)-(order==='col'?2:0))
     distinct.add(record.text)
     let groups=0,scalar=0,ops=0
     for(const [i,r]of record.paths.entries()){
        a.equal(r.warps,boxes[i].n);a.equal(r.instructions,12*u+3+r.moves+r.pads)
        groups+=r.warps*r.loads[0];scalar+=r.warps*r.loads[1];ops+=r.warps*(65536/u)*12*u*32768
        loops++;renaming+=Number(!!r.renamed);moved+=r.renamed;wide+=Number(r.distinct_destinations>12)
        staticCount+=r.instructions-3-r.moves-r.pads
        if(dup){
          a.deepEqual(r.logical_range,[12,12]);a.equal(r.renamed,0);a.equal(r.moves,0)
          if(u===64)a.equal(r.instructions,773)
        }else a(r.logical_range[0]<12&&r.logical_range[1]>12)
        a(/^[a-f0-9]{64}$/.test(r.body))
     }
     a.deepEqual([groups,scalar],k==='sum'?[20400,11220]:[21420,11560])
     a.equal(ops,operations)
   }
 }
 a.deepEqual([distinct.size,loops,staticCount,renaming,wide,moved],[32,112,40320,38,38,1100])
 return {full:!!raw,loops,staticCount,renaming,wide,moved}
}
if(require.main===module)console.log('Checked CPU model only',verify(process.argv.slice(2)))
module.exports={verify,entry,scoreboard,specs}
