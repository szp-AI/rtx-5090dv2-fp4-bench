'use strict'
// Read K128 fragments directly from the packed input. No device APIs.
const fs = require('node:fs'),path = require('node:path'), A = require('node:assert/strict')
const hash = x=>require('node:crypto').createHash('sha256').update(x).digest('hex')
const W=4177920, N=65536, panels=510
const models={s04:4,s08:8,s16:16,s32:32,alt8:8,grp8:8}
const matrix=[0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6]
const masks=[4,8,12,9,13,14]
function must(v){if(!v)throw Error('R99 input or output mismatch')}
function coord() {
 const point=[]
 for(let r=0;r<=1024;r++)for(let x=-32;x<=32;x++) {
   const y=Math.sqrt(r-x*x)
   if(!Number.isInteger(y))continue
   if(y>0)point.push([x,-y,r])
   point.push([x,y,r])
 }
 A.equal(point.length,3209)
 const bins=Array.from({length:1023},()=>[])
 for(let i=127;i<point.length;i+=128)for(let j=63;j<point.length;j+=64) {
   const size=point[i][2]+point[j][2]
   if(size<=1022)bins[size].push([i-127,j-63])
 }
 const all=bins.flat()
 A.equal(all.length,598)
 const g=all.slice(0,panels)
 A.equal(new Set(g.map(v=>v[0]*4096+v[1])).size,panels)
 return {point,g}
}
function expected(p,q) {return [96+p[0],96+p[1],96+q[0],96+q[1],p[2]+q[2]+2]}
function proofs(manifest) {
 const {point,g}=coord()
 A.equal(manifest.source,'59c51679353416a066e5cafec28ff113df10eb7d')
 A.equal(manifest.version,1)
 A.deepEqual(manifest.parts,models)
 A.deepEqual([manifest.words,manifest.steps,manifest.n,manifest.device,manifest.score_credit],[W,N,N/2,false,0])
 const back=new Int32Array(65*65).fill(-1)
 for(let i=0;i<point.length;i++) {
   const [x,y,s]=point[i],k=(x+32)*65+y+32
   must(x*x+y*y===s&&back[k]===-1)
   back[k]=i
 }
 const inverse=new Map(g.map(([x,y],i)=>[x*4096+y,i]))
 let high=0,highPart=0
 for(let tile=0;tile<panels;tile++){
   const [r,c]=g[tile]
   for(let i=0;i<128;i++)for(let j=0;j<64;j++) {
     const p=point[r+i],q=point[c+j]
     const a=back[(p[0]+32)*65+p[1]+32],b=back[(q[0]+32)*65+q[1]+32]
     must(a%128===i&&b%64===j&&inverse.get((a&~127)*4096+(b&~63))===tile)
     high=Math.max(high,p[2]+q[2]+2)
     highPart=Math.max(highPart,p[2]+1,q[2]+1)
   }
 }
 const cases=[0,2,3].map(j=>expected(point[0],point[j]))
 const records=[]
 for(const s of [4,8,16,32]){
   const h=N/s
   const wrong=(k)=>Math.fround((h*(s-2))*cases[0][k]+h*cases[1][k]+h*cases[2][k])-N*cases[0][k]
   A.deepEqual([0,1,2,3,4].map(wrong),[0,0,0,0,2*h])
   records.push([s,h,wrong(4)])
 }
 A.deepEqual(manifest.geometry,{points:3209,eligible:598,panels:510,max_side:highPart,max_unit:high,
    partial_bound:high*(N/4)+64*36,merge_bound:high*32,same_code:cases,balanced:records})
 must(high*(N/4)+64*36<2**24&&high*32<2**24)
 return {point,g}
}
function checkSet(axis,x,y,book,geo,combined,checkDigest=true){
 A.equal(x.length,12552120)
 A.equal(y.length,W*4)
 const range=[Infinity,-Infinity],diff=[0,0,0], {point,g}=geo
 const words=new Uint16Array(W)
 let top=0
 for(let t=0;t<panels;t++) {
   const [r,c]=g[t],off=t*24576,meta=12533760+t*36,m=masks[t%6]
   for(let i=0;i<8;i++)A.equal(x.readUInt32LE(meta+4*i),m*0x11111111)
   A.equal(x.readUInt32LE(meta+32),0x7f7f7f7f)
   must(x.subarray(off+8192,off+24576).every(byte=>byte===0))
   // Decompose physical vectors lane by lane, including the ignored K positions.
   const a=new Int8Array(128*64),b=new Int8Array(64*128)
   for(let tile=0;tile<16;tile++)for(let lane=0;lane<32;lane++)for(let word=0;word<4;word++){
     const w=x.readUInt32LE(off+512*tile+16*lane+4*word)
     for(let nib=0;nib<8;nib++){
       const value=matrix[w>>>(nib*4)&15]
       must(Number.isInteger(value)&&value!==0)
       if(tile<8){
         const row=16*tile+(lane>>2)+8*(word&1)
         const k=32*(word>>1)+8*(lane&3)+nib
         a[row*64+k]=value
       }else{
         const col=8*(tile-8)+(lane>>2)
         b[col*128+32*word+8*(lane&3)+nib]=value
       }
     }
   }
   // For each K coordinate at least one side is constant across the panel.
   // Factor only after checking that property on the physical operands.
   const left=new Int32Array(128),right=new Int32Array(64)
   let h=0
   for(let k=0;k<128;k++){
     const pair=(k%8)>>1
     if(pair!==(m&3)&&pair!==(m>>2)){
       for(let j=0;j<64;j++)must(b[j*128+k]===1)
       continue
     }
     if(axis<2||(axis===4&&h<32)){
       const value=b[k]
       for(let j=0;j<64;j++)must(b[j*128+k]===value)
       for(let i=0;i<128;i++)left[i]+=a[i*64+h]*value
     }else{
       const value=a[h]
       for(let i=0;i<128;i++)must(a[i*64+h]===value)
       for(let j=0;j<64;j++)right[j]+=b[j*128+k]*value
     }
     h++
   }
   A.equal(h,64)
   for(let i=0;i<128;i++)for(let j=0;j<64;j++){
     const p=point[r+i],q=point[c+j]
     const target=axis===4?p[2]+q[2]+2:96+(axis<2?p[axis]:q[axis-2])
     const v=left[i]+right[j]
     must(v===target&&v>0&&v<=956)
     const z=y.readFloatLE(4*top)
     must(z===v*N)
     for(let s=4;s<=32;s*=2){
         let leaf=Math.fround(v*(N/s)),k=1
         while(k<s){leaf=Math.fround(leaf+leaf);k*=2}
         must(leaf===z)
     }
     range[0]=Math.min(range[0],v)
     range[1]=Math.max(range[1],v)
     words[top++]=v
   }
 }
 A.equal(top,W)
 for(let i=0;i<W;i++){
   const col=+(words[i]!==words[i^1]), row=+(words[i]!==words[i^512])
   const panel=+(words[i]!==words[(i+8192)%W])
   diff[0]+=col
   diff[1]+=row
   diff[2]+=panel
   combined[i]|=col|(row<<1)|(panel<<2)
 }
 A.equal(book.id,axis)
 A.deepEqual(book.range,range)
 A.deepEqual(book.differences,diff)
 if(checkDigest){
   A.equal(hash(x),book.input)
   A.equal(hash(y),book.expected)
 }
}
function verify(ref,folder,negative=false){
 const geo=proofs(ref),union=new Uint8Array(W)
 A.equal(ref.files.length,5)
 let failures=0
 for(let i=0;i<5;i++){
    const read=ext=>fs.readFileSync(path.join(folder,'position'+i+'.'+ext))
    const x=read('bin'),y=read('f32'),row=ref.files[i]
    checkSet(i,x,y,row,geo,union)
    if(negative) {
      // Reject corrupted data on semantic checks before relying on any file digests.
      for(const [buf,j,val] of [[x,0,0],[x,0,(x[0]&0xf0)|7],[x,4096,0],[x,8192,1],
                               [x,12533760,0],[x,12533760+32,0],[y,0,y[0]^1]]) {
         const save=buf[j]
         must(save!==val)
         buf[j]=val
         A.throws(()=>checkSet(i,x,y,row,geo,union,false))
         buf[j]=save
         failures++
      }
    }
 }
 must(union.every(v=>v===7))
 A.deepEqual(ref.combined,[W,W,W])
 A.deepEqual(ref.uniform,[0,0,0])
 return {words:W,axes:5,substitutions:3*W,fixtures:failures}
}
if(require.main===module){
 const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,'place99.json')))
 if(process.argv[2])console.log(verify(manifest,process.argv[2],true))
 else{proofs(manifest);console.log('Geometry checked. Add a directory argument for all five files.')}
}
module.exports={proofs,verify,coord}
