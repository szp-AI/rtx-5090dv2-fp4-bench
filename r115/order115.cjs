'use strict';
// Independent check of the chronological regression using the preserved R74 path solver.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict'),z=require('node:zlib');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r107'))?'..':'../release');
const {validate,sha,WORDS}=require(root+'/r107/stream107.cjs');
const {run,measure,earliest}=require(root+'/r74/streams74.cjs');
const {readRun}=require(root+'/r74/check74.cjs');
const read=f=>JSON.parse(fs.readFileSync(path.join(root,f)));
function terminal(rows,stop,rate=1){
  const end=rows.at(-1).slice();
  A(Number.isSafeInteger(stop)&&end[3]<=stop&&stop<=end[4]);
  end[3]=stop;
  return run(rows.slice(0,-1).concat([end]),rate,2000000);
}
function ending(){
  const d=30000000,n=2048,start=13e9+1000;
  const rows=[],decisions=[],logs=[];
  for(let i=0;i<n;i++){
    const x=start+200000+i*d,h=x+2*d+14000000;
    if(i%16===0){
      decisions.push(x+(i?5000000-d:-10000)-1000);
      logs.push(Buffer.alloc(1664,logs.length%251));
    }
    rows.push([x,x+1500000,x+2000000,x+3000000,x+d+2100000,h,h+2100000,h+7100000,
          300000,400000,d-100000,200000,550000,d+1350000]);
  }
  const last=rows.at(-1)[5],drain=last+7300000;
  rows.at(-1)[4]=last-85000;
  [75000,35000,0].forEach((lag,j)=>{
    const h=last-lag; rows[n-3+j].splice(5,3,h,h+15000,h+20000);
  });
  const legacy=run(rows,1,2000000);A(legacy.feasible);
  const cases=[690000,90000].map(before_return_ns=>{
    const stop=last-before_return_ns;
    validate({rows,decisions:decisions.concat(stop),start_ns:start,boot_ns:start+5000,drain_ns:drain,
       close_ns:drain+1000,end_ns:drain+100000,units:n,words:n*WORDS,errors:0,guards:true,
       record_hash:sha(Buffer.concat(logs)),page_hashes:logs.map(sha)},false,'pilot',logs);
    const attempts=[1,10].map(rate=>terminal(rows,stop,rate));
    if(before_return_ns===90000)A.throws(()=>witness(rows,stop));else A.deepEqual(witness(rows,stop),attempts[0]);
    return {before_return_ns,attempts};
  });
  return {legacy,cases,download_ns:550000,simulated:true};
}
function witness(rows,stop){
  const q=terminal(rows,stop);
  A(q.feasible,'no joint event timeline');
  return q;
}
function fragment(rows,rate){
  const counts=new Map();
  for(let i=0;i<rows.length-2;i++){
    let prev=[0,0,0,0,0,0],miss=0;
    for(let k=i;k<i+3;k++){
      const row=rows[k],after=k===i+2?row[3]:rows[k+1][2];
      prev=earliest(row.slice(8),[Math.max(prev[1],row[1]*1000),prev[3],Math.max(prev[5],after*1000)],rate,2000000);
      A(prev);
      miss=prev[5]-row[5]*1000;
      if(miss>0)break;
    }
    const k=Math.max(miss,0);counts.set(k,1+(counts.get(k)||0));
  }
  const tested=rows.length-2;
  return {tested,conflicts:tested-counts.get(0),misses_ps:[...counts].sort(([a],[b])=>a-b)};
}
function model(ordered){
  const n=86096,d=Math.ceil((1800e9-3000000)/(n-1)),start=13e9+1000;
  const rows=[],decisions=[],logs=[];
  for(let i=0;i<n;i++){
    const x=start+200000+i*d,h=x+2*d+14000000;
    if(i%16===0){
      decisions.push(x+(i?5000000-d:-10000)-1000);
      logs.push(Buffer.alloc(1664,logs.length%251));
    }
    const pause=(ordered?i<n/2:i%2===0)?31000000:400000;
    rows.push([x,x+1500000,x+2000000,x+3000000,x+(i===n-1?3300000:d+2100000),h,h+2100000,h+7100000,
          300000,pause,d-100000,200000,550000,pause+d+950000]);
  }
  decisions.push(rows.at(-1)[0]+3100000);
  const drain=rows.at(-1)[5]+7300000;
  const seg={rows,decisions,start_ns:start,boot_ns:start+5000,drain_ns:drain,close_ns:drain+1000,end_ns:drain+100000,
    units:n,words:n*WORDS,errors:0,guards:true,record_hash:sha(Buffer.concat(logs)),page_hashes:logs.map(sha)};
  validate(seg,false,'duration',logs);
  const attempts=[1,10].map(permille=>({permille,pad_ps:2000000,
     joint:run(rows,permille,2000000),triple:fragment(rows,permille)}));
  if(ordered)A.deepEqual(witness(rows,decisions.at(-1)),attempts[0].joint);else A.throws(()=>witness(rows,decisions.at(-1)));
  return {attempts,elapsed_ns:seg.end_ns-start,result_count:n,timeline:sha(JSON.stringify(rows))};
}
function replay(){
  const data=JSON.parse(fs.readFileSync(path.join(__dirname,'order115.json')));
  const c=read('r74/catalog74.json'),raw=read('r74/streams74.json');
  for(const mode of ['pilot','duration']){
    const b=readRun(c[mode],mode),d=JSON.parse(z.gunzipSync(b));
    const s=measure(d,b);A.deepEqual(s,raw[mode]);const proof=witness(d.segment.rows,d.segment.decisions.at(-1));
    A.deepEqual(data.original[mode],{source:sha(b),shots:d.segment.rows.length,permille:1,pad_ps:2000000,...proof});
  }
  A.deepEqual(data.tail,ending());
  A.equal(data.credited_device_results,0);A.deepEqual(data.policy,{permille:1,pad_ps:2000000});
  const {ordered,alternating}=data.illustration;
  A.equal(ordered.synthetic_check,alternating.synthetic_check);
  for(const [flag,result] of [[true,ordered],[false,alternating]]){
    const {synthetic_check,...rest}=result;
    A.deepEqual(model(flag),rest);
    console.log('R115 synthetic sequence',flag?'ordered':'alternating',rest.attempts.map(q=>q.triple.conflicts));
  }
}
if(require.main===module)replay();
module.exports={witness,replay};
