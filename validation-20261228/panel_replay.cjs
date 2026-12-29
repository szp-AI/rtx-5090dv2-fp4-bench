'use strict'
// Rebuild synthetic inputs with scalar indices, outputs with signed character sums.
// No Python, native experiment DLLs, GPU drivers or original benchmark code.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict')
const H=()=>require('node:crypto').createHash('sha256')
const sha=d=>H().update(d).digest()
const get=n=>JSON.parse(fs.readFileSync(path.join(__dirname,n+'.json'),'utf8'))
const params=[[53776192,741130240],[27552821,617404485]]
const range=(n,f)=>Array.from({length:n},(_,i)=>f(i))
const codes=[4,8,12,9,13,14]
const parity=i=>(0x6996>>((i^(i>>>4))&15))&1
function genWeights(seed){
  // Single 32-bit word init_by_array for generating Python's choices.
  const m=new Uint32Array(624)
  m[0]=19650218
  const mix=(i,c)=>Math.imul(m[i-1]^(m[i-1]>>>30),c)
  for(let i=1;i<624;i++)m[i]=mix(i,1812433253)+i
  let i=1
  for(const [c,n] of [[1664525,624],[1566083941,623]]){
    for(let j=0;j<n;j++){
      m[i]=(m[i]^mix(i,c))+(n===624?seed:-i)
      if(++i===624){m[0]=m[623];i=1}
    }
  }
  m[0]=0x80000000
  // The first 256 outputs are enough. Include the wrapped recurrence.
  for(let j=0;j<624;j++){
    const x=(m[j]&0x80000000)|(m[(j+1)%624]&0x7fffffff)
    m[j]=m[(j+397)%624]^(x>>>1)^((x&1)?0x9908b0df:0)
  }
  function next(j){
    let x=m[j]
    x^=x>>>11
    x^=(x<<7)&0x9d2c5680
    x^=(x<<15)&0xefc60000
    return (x^(x>>>18))>>>30
  }
  return range(2,a=>{
    const w=range(64,j=>[-2,-1,1,2][next((a*64+j)*2)])
    if(w.filter(x=>Math.abs(x)===2).length%2===0)w[63]=Math.abs(w[63])===2?1:-2
    return w
  })
}
function signs(z,d){
  const mask=0x3ffffff, a=(Math.imul(z,2*d+3)+153973*d)&mask
  const b=(Math.imul(a^0x2345678,0x183def1)+d)&mask
  const bits=[a,b].flatMap(x=>range(26,j=>(x>>>j)&1))
  for(let j=0;j<3;j++)bits.push(parity((a>>>(6*j))&63))
  let j=0
  return range(64,i=>i===5?1:i<6||i===8||i===16||i===32?0:bits[j++])
}
const char=range(64,i=>range(64,j=>parity(i&j)))
const bank=params.map(([offset,seed])=>{
  const w=genWeights(seed)
  const transformed=w.map(row=>char.map(bits=>row.reduce((n,x,i)=>n+(bits[i]?-x:x),0)))
  return {offset,w,transformed}
})
const places=c=>[2*(c&3),2*(c&3)+1,2*(c>>2),2*(c>>2)+1]
for(let i=0;i<6;i++){
  assert.ok((codes[i]&3)<(codes[i]>>2))
  assert.deepEqual(places(codes[i]).concat(places(codes[5-i])).sort(),[0,1,2,3,4,5,6,7])
}
const aMap=range(128*64,t=>{
  const r=t>>>6,k=t&63,j=k>>>3
  const frag=128*(r>>>4)+16*(r&7)+((r>>>3)&1)
  const p=4*(frag+4*(j&3)+2*(j>>>2))+((k>>>1)&3)
  const aux=8192*(1+(k>>>5))+4*(frag+8*(j&1)+(j&2)+4*((k>>>2)&1))+(k&1)*2+((k>>>1)&1)
  return [p,aux]
})
const bMap=range(64*128,t=>{
  const c=t>>>7,k=t&127,j=k>>>3
  const p=4096+4*(16*c+4*(j&3)+(j>>>2))+((k>>>1)&3)
  const aux=8192*(1+(k>>>6))+4096+4*(16*c+8*(j&1)+((j&7)>>>1)+4*(k&1))+((k>>>1)&3)
  return [p,aux]
})
assert.equal(new Set(aMap.concat(bMap).flat()).size,24576)
function reconstruct(index,m=510){
  const {offset,w,transformed}=bank[Math.floor(index/86080)]
  const id=index%86080
  const input=Buffer.alloc(m*(24576+36)), result=Buffer.alloc(m*32768)
  const out=new Float32Array(result.buffer,result.byteOffset,m*8192)
  for(let j=0;j<m;j++){
    const z=(Math.imul(id*510+j,0x15739b1)+offset)&0x3ffffff
    const desc=m*24576+36*j,at=24576*j,bcol=signs(z,3)
    input.fill(127,desc+32,desc+36)
    for(let a=0;a<2;a++){
      const kind=(j+id)%6, code=codes[a?5-kind:kind], target=places(code)
      input.fill(17*code,desc+16*a,desc+16*a+16)
      const row=signs(z,4+a),common=signs(z,a+1),shift=(z>>>(6*a))&63
      for(let r=0;r<64;r++){
        const ar=64*a+r, signA=row[r], signB=bcol[r]^(a&&((r&3)===3))
        for(let k=0;k<64;k++){
          const t=common[k]^char[r][k]
          const va=1+8*(signA^t)
          const [p,u]=aMap[ar*64+k]
          input[at+p]|=va<<((k&1)*4)
          input[at+u]=va*4
          const vb=Math.abs(w[a][k])+8*(t^signB^char[shift][k]^(w[a][k]<0))
          const column=(k>>>2)*8+target[k&3]
          const [q,v]=bMap[r*128+column]
          input[at+q]|=vb<<((column&1)*4)
          input[at+v]=vb*4
        }
        for(let c=0;c<64;c++){
          const neg=signA^bcol[c]^(a&&((c&3)===3))
          out[j*8192+ar*64+c]=transformed[a][shift^r^c]*(neg?-16384:16384)
        }
      }
    }
  }
  return [input,result]
}
function batch(k){
  const inputs=H(),outputs=H(),batch=H()
  for(let i=16*k;i<16*k+16;i++){
    const [input,data]=reconstruct(i)
    inputs.update(sha(input));outputs.update(sha(data));batch.update(data)
  }
  return {batch:k,input_leaves:inputs.digest('hex'),output_leaves:outputs.digest('hex'),batch_output:batch.digest('hex')}
}
function verify(){
  const run=get('gpu_run'),sample=get('panel_sample'),plan=get('stream_plan')
  assert.equal(run.mode,'duration')
  assert.equal(run.image,plan.arms.q0.image)
  assert.equal(run.tag,'q0')
  assert.ok(run.n>=48&&run.n<=172160&&run.n%16===0)
  const logical=510*128*64*(128*2)*65536
  const counts={warp_matrix_operations:logical/(16*8*128*2),logical_ops:logical,retained_fma:logical/4,
    retained_ops:logical/2,repetitions:65536,output_words:510*8192,exact_fp32:true}
  const samples=[0,Math.floor((run.n-16)/32),run.n/16-1].map(batch)
  assert.deepEqual(sample,{schema:'independent-R36-sample/1',tag:run.tag,source:plan.arms.q0.source,
            artifact:run.artifact,receipts:run.receipts,counts,samples})
  console.log('Scalar re-creation matched 48 complete inputs, 200540160 FP32 words and 3 batch receipts')
}
if(require.main===module){
  if(process.argv[2]==='--precommit'){
    for(let e=0;e<2;e++){
      const data=fs.readFileSync(path.join(process.argv[3+e],'expected.bin'))
      assert.equal(sha(data).toString('hex'),get('stream_plan').main_manifests[e])
      for(const id of [0,1,16,32767,86079]){
        const off=(id+Math.floor(id/16))*64
        const [i,o]=reconstruct(e*86080+id)
        assert.ok(data.subarray(off,off+32).equals(sha(i)),'input '+id)
        assert.ok(data.subarray(off+32,off+64).equals(sha(o)),'output '+id)
      }
    }
    console.log('Two fixed synthetic plans verified via 10 input and output pairs')
  } else if(process.argv[2]==='--small'){
    for(const id of [0,1,86079,86080,172159])console.log(id,...reconstruct(id,6).map(a=>sha(a).toString('hex')))
  } else verify()
}
module.exports={reconstruct,genWeights,signs,batch}

