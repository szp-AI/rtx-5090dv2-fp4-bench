'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib')
const path=require('node:path'),crypto=require('node:crypto')
const {screen,encode}=require('./marked_clock.cjs'),{offsets}=require('./shift_set.cjs')
const U=1048576,M=8160*U,H=160000
const root=__dirname
function tiny(){
  const list=[],summary=crypto.createHash('sha256')
  const states={}
  let cases=0,maps=0
  for(let i=-1;i<3;i++)for(let j=i+1;j<=3;j++)list.push([i,j])
  for(const t of [[-1,0,2,4],[0,1,2,3]])for(const n of [2,3]){
    function visit(p,lo){
      if(p.length<n){
        for(let i=lo;i<list.length;i++)visit([...p,list[i]],i)
        return
      }
      for(const unit of [1,2]){
        const m=n*unit
        maps+=3**m
        for(let x=0;x<=m;x++)for(let y=0;y<=m-x;y++){
          const v=[x,y,m-x-y],q=offsets(p,t,v,unit)
          summary.update(encode([t,p,unit,v,q])+'\n')
          states[q.state]=(states[q.state]||0)+1;cases++
        }
      }
    }
    visit([],0)
  }
  return {cases,maps,states,digest:summary.digest('hex')}
}
function profile(n,mode){
  const axis=Array.from({length:n+3},(_,i)=>H*i)
  const levels=axis.map((_,i)=>Math.floor(M*Math.max(0,Math.min(i-1,n))/n))
  const counts=levels.slice(1).map((x,i)=>x-levels[i])
  const L=H*n/4
  const times=Array.from({length:8160},(_,i)=>{
    const a=Math.floor(i/2040)*L
    return [a,a+32,a+L-32,a+L]
  })
  let changed=0,tag='b2'
  switch(mode){
    case 'unsynced':case 'entry':case 'at32':{
      const s=mode==='at32'?64:96
      if(mode==='unsynced')tag='t2'
      times[2][0]+=s;times[2][1]+=s;changed++;break
    }
    case 'exit':{
      times[2][2]+=96;times[2][3]+=96;changed++;break
    }
    case 'late':case 'late_t2':{
      if(mode==='late_t2')tag='t2'
      for(let i=0;i<2040;i++)times[changed++][1]=4*H
      break
    }
    case 'split':case 'one_point':case 'vary':case 'none':case 'limited':{
      const extra=mode==='one_point'?0:(mode==='vary'?-H/5:H/5)
      const mass=levels[mode==='none'?177:176]-levels[16]
      while(changed*U<=mass)times[changed++]=[0,axis[15]+extra,axis[175]-extra,L]
      break
    }
    default:assert(mode==='normal'||mode==='prior')
  }
  return {n,mode,tag,changed,...screen(tag,times,axis,counts,mode!=='prior',mode==='limited'?1:8191)}
}
function replay(dir){
  const files={
    fp4:'9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b',
    int8:'4ef93cb9f1e7763a136e4b0b5d43388d6e957b09714b9e873687b53d81fb6a0b',
    h16:'60e7f7cd00ad30c9e42a75ec9297f4a1a74ac9651b5a396134184fb8ba24b4aa',
    h32:'a6eacef1229f3f27968a88141b06829820300bfa59677d80a1a3e5f26cae4ffe'
  }
  const out=[]
  for(const [name,expected] of Object.entries(files)){
    const blob=fs.readFileSync(path.join(dir,name+'.json.gz'))
    assert.equal(crypto.createHash('sha256').update(blob).digest('hex'),expected)
    const runs=JSON.parse(z.gunzipSync(blob)).count
    assert.equal(runs.length,3)
    runs.forEach(([steps,waves],j)=>{
      const tasks=[],points=[0],v=[]
      for(const [first,...gaps] of waves){
        let a=first*32
        for(const gap of gaps){
          tasks.push([a,a+32*gap])
          a+=32*gap
        }
      }
      assert.equal(tasks.length,21760)
      for(const [dt,,,x] of steps){
        points.push(points.at(-1)+dt)
        v.push(x)
      }
      const answer=offsets(tasks,points,v,16384)
      assert.equal(answer.state,'fixed')
      out.push([name,j,answer.ranges[0]])
    })
  }
  return out
}
function negatives(){
  const start=[[[0,1]],[0,1],[1],1],options=[
    [[],[[0,0]],[[1,0]],[[false,2]]],[[0,0],[0],[0,true],[0,2,3]],[[2],[true],[0.5],[-1]],[0,-1,true,1.5]
  ]
  let tests=0
  options.forEach((items,i)=>items.forEach(x=>{
    const trial=start.slice();trial[i]=x
    assert.throws(()=>offsets(...trial));tests++
  }))
  return tests
}
assert.equal(process.argv.length,3)
const before=JSON.parse(fs.readFileSync(path.join(root,'clock_cases.json')))
const modes='normal at32 entry exit unsynced late late_t2 split one_point vary none prior limited'.split(' ')
const synthetic=[768,804].flatMap(n=>modes.map(k=>profile(n,k)))
const now={schema:'real-offset-tests-1',synthetic,mass:M,archived:replay(process.argv[2]),
   tiny:tiny(),negative:negatives(),new_device_runs:0}
assert.deepEqual(now,before)
console.log('Reverse sweep and history',now.tiny,now.synthetic.length,now.negative,now.archived.length)
