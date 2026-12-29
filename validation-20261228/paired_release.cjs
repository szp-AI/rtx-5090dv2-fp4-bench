'use strict';
// Replay synthetic group timings. This script never invokes a GPU, a miner
// or a shell. The screen ranking compares rational values by cross products.
const zlib=require('node:zlib'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const load=k=>fs.readFileSync(path.join(__dirname,k+'.json')),read=k=>JSON.parse(load(k));
const {audit}=require('./history_check.cjs');
const compare=(a,b)=>{let q=a[0]*b[1]-b[0]*a[1];return q>0n?1:q<0n?-1:0};
const plus=([a,b],[c,d])=>[a*d+c*b,b*d];
const strCmp=(a,b)=>a<b?-1:a>b?1:0;
function screen(tags,baseline,inputs,salt){
  const out=[];
  for(const input of inputs){
    const list=tags.filter(t=>t!==baseline).sort((a,b)=>strCmp(sha([salt,input,a].join('|')),sha([salt,input,b].join('|'))));
    const order=[baseline];
    while(list.length)order.push(...list.splice(0,4),baseline);
    out.push(...order,...order.reverse());
  }
  return out
}
function rank(seq,clocks,tags,base){
  assert.equal(seq.length,clocks.length);
  const keys=new Map();
  for(const tag of tags){
    if(tag===base)continue;
    const positions=seq.map((v,k)=>v===tag?k:-1).filter(i=>i>=0);assert.equal(positions.length,4);
    let score=[];
    for(const dim of [0,1]){
      const ratios=positions.map(i=>{
        const l=seq.lastIndexOf(base,i-1),h=seq.indexOf(base,i+1);
        assert(l>=0&&h>i&&h-l<=5);
        return [BigInt(clocks[l][dim]*(h-i)+clocks[h][dim]*(i-l)),BigInt((h-l)*clocks[i][dim])];
      });
      const a=plus(ratios[0],ratios[2]),b=plus(ratios[1],ratios[3]);
      score.push(compare(a,b)<=0?a:b,plus(a,b))
    }
    keys.set(tag,score)
  }
  return [...keys.keys()].sort((a,b)=>{
    for(let i=0;i<4;i++){const j=compare(keys.get(b)[i],keys.get(a)[i]);if(j)return j}
    return strCmp(a,b)
  });
}
function simple(){
  const out=[];
  for(let side=0;side<2;side++){
    const s=side?'11101000':'00010111';
    for(let j=0;j<8;j++){
      const rot=side?7-j:j;
      for(let i=-2;i<8;i++)out.push({pos:i,side,bit:Number(s[(i+rot+8)%8])})
    }
  }
  return out
}
function crossed(int8){
  const order=[1,2,4,7,3,8,6,5];
  const parts=[],seen=new Set(),tape=[],width=int8?3:8;
  for(let v=0;v<64;v++){
    if(seen.has(v))continue;
    const row=[];let i=v;
    do{row.push(i);seen.add(i);i=((i%32)<<1)+Number(i<32)}while(i!==v);
    parts.push(row);
  }
  const phases=int8?[[2,0],[3,1],[3,0],[2,1]]:[[0,0],[0,1]];
  for(let half=0;half<=1;half++)for(const [input,side] of (half?[...phases].reverse():phases)){
    const reverse=side!==half;
    for(const block of (reverse?[...parts].reverse():parts)){
      const events=[];
      for(const word of (reverse?[...block].reverse():block)){
        for(const [j,mask] of [63,21,9,27,1,3,40,7,11,26,60,23,31].slice(0,width+5).entries()){
          let raw=word&mask,bit=side;
          while(raw){bit^=raw&1;raw>>=1}
          events.push([j-5,bit])
        }
      }
      const chunk=events.slice(-15).map((v,j)=>[j-20,v[1]]).concat(events);
      for(const [pos,bit] of chunk){
        const index=int8?input:order[(pos+3*side+32)%8];
        const history=pos<0?null:tape.slice(-5).map(z=>z.bit).join('');
        tape.push({pos,side,half,index,bit,history})
      }
    }
  }
  audit(tape.map((v,j)=>[v.side,v.index,v.half,v.pos,v.bit,j,v.history]),int8?'int8':'fp4');
  return tape;
}
function measured(sequence,clocks,unit){
  assert.equal(sequence.length,clocks.length);
  const data=sequence.map((row,i)=>({...row,clock:clocks[i]})).filter(x=>x.pos>=0);
  const by=(k,fn=()=>true)=>{
    const runs=[[0,0],[0,0]];
    for(const x of data)if(fn(x)){runs[x.bit][0]++;runs[x.bit][1]+=x.clock[k]}
    const [[n,a],[m,b]]=runs;
    assert(n===m&&n>0&&Number.isSafeInteger(a)&&Number.isSafeInteger(b));
    return [n*4*unit/(a*1000),n*4*unit/(b*1000),100*(a-b)/b]
  }
  return {metrics:clocks[0].map((_,k)=>by(k)),by,data};
}
function groups(m,k,key,exclude=false){
  return [...new Set(m.data.map(v=>v[key]))].map(t=>m.by(k,v=>(v[key]===t)!==exclude)[2])
}
function dimensions(m,i){return [...groups(m,i,'side'),...groups(m,i,'half')]}
function margin(m,c){
  return [0,1].every(i=>Math.min(...dimensions(m,i))>Math.max(2.244,...dimensions(c,i).map(Math.abs))&&
    Math.min(...groups(m,i,'history'),...groups(m,i,'index',true))>0&&groups(m,i,'index').filter(t=>t>0).length>=6)
}
function original(){
  const survey=read('field_summary');
  if(survey.nominated!=='q0')return survey.nominated;
  const scores=['r61','eight','scale'].map(k=>{
    const r=survey.fp4[k],m=measured(simple(),r.timed_batches,70093866270720);
    return [Math.min(...groups(m,0,'side'),...groups(m,1,'side')),r.label]
  });
  return scores.sort((a,b)=>b[0]-a[0]||strCmp(a[1],b[1]))[0][1]
}
function analyze(d){
  const {kind,clocks:c,summary:s}=d,fp=kind==='twelve',prior=kind==='matrix';
  assert(['matrix','order','twelve'].includes(kind)&&d.schema==='matched-durations/1');
  assert.equal(d.production_th,null);assert.equal(d.device_pass,null);
  const files=fp?['twelve_plan','field_summary']:['k780_inputs',prior?'k780_build':'korder_plan'];
  assert.deepEqual(Object.keys(d.source).sort(),[...files].sort());
  for(const key of files)assert.equal(d.source[key],sha(load(key)));
  const tags=fp?read('twelve_plan').tags:prior?read('k780_build').eligible:read('korder_plan').tags;
  const base=fp?'q0':prior?'old':'cc',unit=fp?70093866270720:7301444403200;
  const order=screen(tags,base,fp?[2,3]:[0,1],fp?'fp4-twelve-27/1':prior?'K780/paired/1':'K780-16-order/1');
  let launches=fp?68:0;
  for(const rows of Object.values(c))for(const row of rows){
    assert(row.length===(fp?3:2)&&row.every(x=>Number.isSafeInteger(x)&&x>0&&x<2e9));
    assert(row[0]<(fp?1400e6:1e9)&&row[1]<(fp?1200e6:800e6)&&row[1]*999<=row[0]*1000+1002000000);
    if(fp)assert(row[2]>=row[0]);
    launches+=4
  }
  assert.equal(launches,s.launches);assert.equal(launches,fp?44884:prior?1456:19584);
  assert.equal(d.compared,fp?launches*4177920:(prior?82:48)*2720*256);
  assert.equal(s.max_gap_ns,Math.max(...d.maximum_gaps_ns));
  assert.equal(s.coverage,s.max_gap_ns<=1e9);
  const ranked=rank(order,c.screen,tags,base);
  assert.equal(ranked[0],s.first);
  const second=ranked.find(v=>v!=='fold28');
  const targets=fp?{placebo:'q0_repeat',twelve:ranked[0],original:original()}:prior?{primary:'fold28',extra:second}:{paired:ranked[0]};
  assert.deepEqual(Object.keys(c).sort(),['screen',...Object.keys(targets)].sort());
  const sequence=prior?simple():crossed(!fp);
  const views={};
  for(const [part,tag] of Object.entries(targets)){
    const key=prior?tag:part,v=s.metrics[key];
    assert.equal(tag,v.tag);
    views[part]=measured(sequence,c[part],unit);
    const names=['wall_ns','event_ns','checked_span_ns'];
    for(const [i,r] of views[part].metrics.entries()){
      const ref=v.metrics[names[i]];
      assert(ref.length===3&&r.every((x,j)=>Number.isFinite(ref[j])&&Math.abs(x-ref[j])<1e-9));
    }
  }
  if(fp)for(const k of ['twelve','original'])assert.equal(s.signals[k],s.coverage?margin(views[k],views.placebo):null);
  if(kind==='order'){
    let m=views.paired;
    assert.equal(s.repeated,s.coverage?[0,1].every(i=>Math.min(...dimensions(m,i),...groups(m,i,'index'),
      ...groups(m,i,'position' in m.data[0]?'position':'pos',true),...groups(m,i,'history'))>0):null)
  }
  return {kind,launches,first:s.first,wall:Object.fromEntries(Object.entries(views).map(([k,v])=>[k,v.metrics[0]]))}
}
if(require.main===module){
  if(process.argv[2]==='--fixtures'){
    const cases=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const d of cases){
      console.log(analyze(d));
      const x=structuredClone(d);x.summary.first='changed';assert.throws(()=>analyze(x));
      const y=structuredClone(d);y.clocks.screen[0][0]=0;assert.throws(()=>analyze(y));
      const z=structuredClone(d);z.summary.production_th=400;z.production_th=400;assert.throws(()=>analyze(z));
    }
  }else{
    const names={matrix:'matrix_pair',order:'order_pair',twelve:'twelve_pair'};
    const input=fs.readFileSync(path.join(__dirname,names[process.argv[2]]+'.json.gz'));
    console.log(analyze(JSON.parse(zlib.gunzipSync(input))))
  }
}
module.exports={analyze,screen,rank,crossed,simple,original};

