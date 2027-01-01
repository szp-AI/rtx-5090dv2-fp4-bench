'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),z=require('node:zlib'),path=require('node:path')
const code=require('./warp12_code.cjs')
const hash=(bytes)=>crypto.createHash('sha256').update(bytes).digest('hex')
const read=f=>fs.readFileSync(path.join(__dirname,f))
function decode(x) {
 a(Array.isArray(x)&&x.every(Number.isInteger))
 const [id,n,r,m]=x
 if(id>=0){
   a.equal(x.length,7);a(x[6]<64&&x[6]>=0)
   const reg=x.slice(0,6).map((v,i)=>'R'+v+((x[6]>>i)&1?'.reuse':''))
   return 'OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '+reg.join(', ')+', URZ, 0x0'
 }
 a.equal(x.length,[0,1,2,1,2,4][-id])
 if(id===-5){a([0,1].includes(m));return 'MOV R'+n+', R'+r+(m?'.reuse':'')}
 if(id===-4)return 'BRA.U UP0, 0x'+n.toString(16)
 if(id===-3)return 'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT'
 if(id===-2)return 'UIADD3 UR4, UPT, UPT, UR4, 0x'+n.toString(16)+', URZ'
 return '@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
}
function exercise(negative){
 const stats=code.verify([])
 const data=z.gunzipSync(read('warp12_flow.json.gz'))
 const q=JSON.parse(data),doc=JSON.parse(read('warp12_code.json'))
 a.deepEqual(Object.keys(q),Object.keys(doc.images))
 const boxes={sum:code.specs('sum'),peak:code.specs('peak')}
 let changes=0,checked=0
 for(const [name,list] of Object.entries(q)){
    const img=doc.images[name],kind=name.split('_')[0],u=+name.split('_u')[1]
    a.equal(list.length,img.paths.length)
    for(const [idx,raw]of list.entries()){
       const s=img.paths[idx],mark=raw.map(decode)
       a.equal(mark.length,s.instructions)
       a.equal(hash(JSON.stringify(mark)),s.body)
       const rows=raw.filter(x=>x[0]>=0)
       a.deepEqual(Array.from({length:8},(_,i)=>rows.filter(v=>(v[6]>>i)&1).length),s.reuse)
       const text=rows.map(x=>x.slice(0,6).map(v=>'R'+v).concat('URZ','0x0'))
       const moved=raw.filter(x=>x[0]===-5).map(v=>v[1])
       const run=()=>code.scoreboard(text,img.reg,u,boxes[kind][idx],moved)
       for(const [k,v]of Object.entries(run()))a.deepEqual(v,s[k])
       checked++
       if(negative){
          const labels=text.map(x=>x[1]+'/'+x[2])
          for(const label of new Set(labels)){
             for(const t of [labels.indexOf(label),labels.lastIndexOf(label)]){
                const saved=text[t][3]
                text[t][3]=text.findLast(x=>x[3]!==saved)[3]
                a.throws(run,a.AssertionError)
                text[t][3]=saved;changes++
             }
          }
       }
    }
 }
 a.equal(checked,stats.loops);a.equal(changes,negative?2688:0)
 return {checked,changes,hash:hash(data)}
}
if(require.main===module){
 const args=process.argv.slice(2)
 a(!args.length||args.length===1&&args[0]==='--tests')
 console.log('CPU scoreboard only',exercise(!!args.length))
}
module.exports={exercise}
