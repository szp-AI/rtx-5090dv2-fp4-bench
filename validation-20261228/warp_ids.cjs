'use strict'
// Independent aggregate: read the existing files, check all 63 substitutions per source
// triple, and compare the receipt. No GPU dependency.
const A=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const sha=x=>require('node:crypto').createHash('sha256').update(x).digest('hex')
const B=4177920,W=510*4, count=()=>Array.from({length:7},()=>[0,0,0,0,0])
const ix=(t,u,i,j,row=0,col=0)=>8192*t+64*(64*(u>>1)+16*i+row)+32*(u&1)+8*j+col
const ints=[0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6]
function need(x){if(!x)throw Error('warp fixture mismatch')}
function readInput(raw){
 A.equal(raw.length,12552120)
 const x=new Int16Array(510*8*8*6)
 const all=new Set()
 for(let p=0;p<510;p++){
   const at=24576*p
   need(raw.subarray(at+8192,at+24576).every(z=>z===0))
   const desc=12533760+p*36
   need(raw.readUInt32LE(desc+32)===0x7f7f7f7f)
   const M=[4,8,9,12,13,14]
   const LA=[],RB=[]
   for(let frag=0;frag<16;frag++){
     const a=frag<8
     const values=new Int8Array(a?64:128)
     for(let lane=0;lane<32;lane++)for(let word=0;word<4;word++){
       const u=raw.readUInt32LE(at+512*frag+16*lane+4*word)
       for(let j=0;j<8;j++){
          const k=(a?(word>>1):word)*32+(lane&3)*8+j,v=ints[(u>>>(4*j))&15]
          need(Number.isInteger(v)&&Math.abs(v)>=1&&Math.abs(v)<=4)
          if(values[k]!==0)need(v===values[k])
          values[k]=v
       }
     }
     need(values.every(n=>n!==0))
     if(a){
        LA.push(values)
        need(raw.readUInt32LE(desc+4*frag)===M[(p+frag)%6]*0x11111111)
     }else RB.push(values)
   }
   for(let i=0;i<8;i++)for(let j=0;j<8;j++)for(let h=0;h<6;h++){
      const ma=M[h]
      let total=0,pos=0
      for(let k=0;k<128;k+=2)if(((k/2)&3)===(ma&3)||((k/2)&3)===(ma>>2)){
        total+=LA[i][pos++]*RB[j][k]+LA[i][pos++]*RB[j][k+1]
      }
      need(pos===64)
      const ai=(p+i)%8,bj=(3*p+j)%8
      need(total===48*(ai<4?ai-4:ai-3)+6*bj+h-25)
      x[384*p+48*i+6*j+h]=total
      all.add(total)
   }
 }
 A.equal(all.size,384)
 need([...all].every(n=>(n>=-217&&n<=-26)||(n>=23&&n<=214)))
 return x
}

function oldMask(raw){
 // Any allowed mask selects four values in each K8. At fixed column and K32,
 // all eight nibbles in each of the four lane words are the same signed half.
 A.equal(raw.length,12552120)
 for(let t=0;t<510;t++){
   for(let c=0;c<64;c++)for(let part=0;part<4;part++){
     const z=24576*t+4096+64*c+4*part
     const v=raw.readUInt32LE(z)
     need(v===0x11111111||v===0x99999999)
     for(let lane=1;lane<4;lane++)need(raw.readUInt32LE(z+16*lane)===v)
   }
   const labels=12533760+36*t
   for(let i=0;i<8;i++){
     const q=raw.readUInt32LE(labels+4*i)
     need((q&3)<(q>>>2&3)&&q===(q&15)*0x11111111)
   }
   for(let base of [0,4]){
     const start=t*24576+base*512
     need(raw.subarray(start,start+512).equals(raw.subarray(start+1536,start+2048)))
   }
 }
}
function grades(y,step,x) {
 A.equal(y.length,B*4)
 for(let p=0;p<510;p++)for(let r=0;r<128;r++)for(let c=0;c<64;c++){
    const i=r>>4,j=c>>3
    const got=y.readFloatLE(4*(8192*p+64*r+c))
    need(got===step*x[384*p+48*i+6*j+(p+i)%6])
 }
}
function events(y,x){
 const stat=count()
 for(let t=0;t<510;t++)for(let u=0;u<4;u++){
    const value=(r,c,m)=>x[384*t+48*(4*(u>>1)+r)+6*(4*(u&1)+c)+(t+4*(u>>1)+m)%6]
    for(let src=0;src<16;src++){
       const i=src>>2,j=src&3
       for(let dst=0;dst<16;dst++){
          const r=dst>>2,c=dst&3
          let n=0
          if(!x) {
             let a=ix(t,u,i,j),b=ix(t,u,r,c)
             for(let h=0;h<16;h++,a+=64,b+=64)for(let z=0;z<8;z++)n+=+(y[a+z]!==y[b+z])
          }
          for(let m=0;m<4;m++){
             const kind=+(i!==r)+2*(m!==i)+4*(j!==c)
             if(kind===0)continue
             if(x)n=value(i,j,i)===value(r,c,m)?0:128
             const row=stat[kind-1]
             row[0]++
             row[n===0?1:n===128?3:2]++
             row[4]+=n
          }
       }
    }
 }
 A.equal(stat.reduce((k,q)=>k+q[0],0),W*16*63)
 return stat
}
function proof(doc) {
 A.equal(doc.version,1)
 A.equal(doc.device,false)
 A.equal(doc.qualification,null)
 A.deepEqual(doc.domain,{values:384,ranges:[[-217,-26],[23,214]],max_prefix:14222336})
 A.deepEqual(doc.cols,['tests','silent','partial','all','words'])
 A.deepEqual(doc.counts.map(g=>g.reduce((n,r)=>n+r[1],0)),[750720,750720,163200,0])
 A.equal(doc.host.new_right,96)
 A.equal(doc.host.new_faults,224)
 A.equal(doc.host.coverage,96*B)
 A.equal(doc.host.changed,B/8)
 const order=JSON.parse(fs.readFileSync(path.join(__dirname,'lane_order.json')))
 const names=Object.keys(order.programs)
 A.equal(names.length,32)
 A.deepEqual(doc.programs,Object.fromEntries(names.map(k=>[k,order.programs[k].source])))
}
function trial(text,doc){
 const records=text.replaceAll('\r','').trimEnd().split('\n')
 let total=0
 for(const group of [0,1,2,3]){
   const top=group===3
   for(const n of top?[1,16384,32768]:[32768]){
      A.equal(records.shift(),['case',group,n].join(' '))
      for(let i=0;i<32;i++){
        if(!top&&i!==0&&i!==31)continue
        for(let f=0;f<(n===32768?8:1);f++){
           const times=(top&&f!==0)||(group===2&&f>=4)?B/8:0
           if(f>0&&!top)A.equal(doc.host.old[group][f-1],times)
           A.equal(records.shift(),[i,128,n,f,times,times].join(' '))
           total++
        }
      }
   }
 }
 A.deepEqual(records,['WARP INPUT HOST PASS'])
 A.equal(total,368)
 A.equal(sha(text.replaceAll('\r','')),doc.host.receipt)
}
function verify(doc,folder,text) {
 proof(doc)
 trial(text,doc)
 const read=n=>fs.readFileSync(path.join(folder,n))
 const base=JSON.parse(fs.readFileSync(path.join(__dirname,'scale_bytes.json')))
 const col=JSON.parse(fs.readFileSync(path.join(__dirname,'column_marks.json')))
 for(let i=0;i<3;i++){
   const file='set'+i,bin=file+'.bin',output=file+'-65536.f32'
   const raw=read(bin),ref=read(output)
   A.equal(sha(raw),i<2?base.sets[i].input:col.files[bin])
   A.equal(sha(ref),i<2?base.sets[i].outputs[65536]:col.files[output])
   oldMask(raw)
   A.equal(ref.length,4*B)
   const words=new Uint32Array(ref.buffer,ref.byteOffset,B)
   A.deepEqual(events(words,null),doc.counts[i])
 }
 const raw=read('set3.bin')
 A.equal(sha(raw),doc.files['set3.bin'])
 const x=readInput(raw)
 for(const n of [2,32768,65536]){
   const name='set3-'+n+'.f32',y=read(name)
   A.equal(sha(y),doc.files[name])
   grades(y,n,x)
 }
 A.deepEqual(events(null,x),doc.counts[3])
 let faults=0
 for(const j of [0,512,4096,8192,12533760,12533792]){
    raw[j]^=1
    A.throws(()=>readInput(raw))
    raw[j]^=1
    faults++
 }
 for(const bad of [text.replace('31 128 32768 7 522240','31 128 32768 7 0'),text.slice(2),text+'X']){
    A.throws(()=>trial(bad,doc));faults++
 }
 return {inputs:4,programs:32,records:368,alternatives:W*16*63,corruptions:faults}
}
if(require.main===module){
 const d=JSON.parse(fs.readFileSync(path.join(__dirname,'warp_ids.json')))
 console.log(verify(d,process.argv[2],fs.readFileSync(process.argv[3],'ascii')))
}
module.exports={verify,events,readInput,proof,trial}
