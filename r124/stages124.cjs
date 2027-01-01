'use strict';
// Verify the coupling of the two recorded files per stage. The original score checks remain separate.
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict'),z=require('node:zlib');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r118'))?'..':'../release');
const {sha}=require(root+'/r107/stream107.cjs');
const {policy,identity}=require('./check124.cjs');
const files=['inputs118.py','receiver118.py','core118.py','review118.py','session118.py'];
const rules={105:[88,1543,672,193],116:[56,535,112,193],106:[18,1854,0,0],113:[18,1080,0,0]};
function transfers(k){
  const [n,results,starts,kept]=rules[k];
  return {loaded:n,returned:n,inputs_after:n,seeded:results-kept,kept,starts,c_after:starts,results};
}
function check(base,want){
  const stages={},data={};
  const acquisition=Object.fromEntries(files.map(k=>[k,sha(fs.readFileSync(path.join(root,'r118',k)))]));
  for(const k of [105,116,106,113]){
    const p=path.join(base,'stage'+k);
    if(!fs.existsSync(p+'.json.gz'))continue;
    const [payload,meta]=['.json.gz','.evidence.json.gz'].map(s=>fs.readFileSync(p+s));
    const doc=JSON.parse(z.gunzipSync(payload)),info=JSON.parse(z.gunzipSync(meta));
    const previous={};
    for(const dep of k===105?[]:k===116?[105]:[105,116]){
      A(stages[dep]);previous[dep]=stages[dep].files;
    }
    if(k===106||k===113)A.equal(doc.validation,data[105].toString('base64'));
    A.equal(doc.complete,true);
    A.equal(doc.rows.length,rules[k][1]);
    const t=transfers(k);
    A.deepEqual(info,{stage:k,acquisition,previous,payload:sha(payload),transfers:t,board:info.board});
    const counts=identity(info.board,doc);
    A.equal(counts.polls,doc.samples.length+doc.rechecks.length);
    stages[k]={files:[sha(payload),sha(meta)],records:doc.rows.length,counts,transfers:t,
      samples:doc.samples.length,retries:doc.rechecks.length};
    data[k]=payload;
  }
  A(stages[105]);
  const actual={stages,series:policy()};
  A.deepEqual(actual,want);
  return actual;
}
function test(){
  for(const [row,n,good,bad] of [[[2,2,1,1,2,1],2,1,2],[[3,3,2,2,3,1],3,2,1]]){
    const q=[0,3,0,1,2,3,n,n,n,good];
    const doc={paired_queries:[q],samples:Array(15).fill({})};
    const receipt={observations:[row],management:20,context:2,
      summary:{polls:1,dual:1,min_valid:row[2]+row[3]-row[5],min_shared:1}};
    identity(receipt,doc);q[9]=bad;A.throws(()=>identity(receipt,doc));
    q[9]=good;q[1]=1;A.throws(()=>identity(receipt,doc));
    q[1]=3;q[8]=1.5;A.throws(()=>identity(receipt,doc));
  }
  console.log('Joint upper, lower, channel and integer checks passed');
}
module.exports={check};
if(require.main===module){
  const [action,base,...more]=process.argv.slice(2);
  A.equal(more.length,0);
  if(action==='--self-test')test();
  else{
    A.equal(action,'--records');A(base);
    const out=check(base,JSON.parse(fs.readFileSync(0)));
    console.log('Stage files and counts verified',Object.keys(out.stages));
  }
}
