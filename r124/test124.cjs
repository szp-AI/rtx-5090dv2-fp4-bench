'use strict';
// All fixture sources carry an explicit marker. The corresponding live reviews reject them.
const A=require('node:assert/strict'),z=require('node:zlib');
const {assess,verify}=require('./check124.cjs');
const path=require('node:path'),fs=require('node:fs');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r107'))?'..':'../release');
const {same}=require(root+'/r107/stream107.cjs');
const b64=s=>Buffer.from(s,'base64');
function trial(data,key){
  A.equal(data.test_only,true);A.equal(data.cases.length,2);
  const files=Object.fromEntries(Object.entries(data.files).map(([k,v])=>[k,k==='93'?v.map(b64):b64(v)]));
  let rejected=0;
  for(const [k,item] of data.cases.entries()){
    const checks=k?data.checks:{113:data.checks[113]},used=k?files:{113:files[113]};
    const d=assess(used,checks,true);A.deepEqual(d,item.selection);
    A.throws(()=>assess(used,checks,false));rejected++;
    const b=b64(item.prior[0]),r=verify(b,null,d,key,null,true);
    same(r,item.prior[1]);A.throws(()=>verify(b,null,d,key,null,false));rejected++;
    if(k===0){
      A.equal(r.prefix.label,'tap1');A.equal(d.ranked.length,1);
      const blank=JSON.parse(z.gunzipSync(b));
      function reject(modify){
        const v=structuredClone(blank);
        modify(v);
        const bytes=z.gzipSync(JSON.stringify(v),{level:1});
        A.throws(()=>verify(bytes,null,d,key,null,true));rejected++;
      }
      for(const i of [0,5,6,11,12,29,30,179,180,359,360,2047]){
        for(let c=0;c<7;c++)reject(v=>{v.prefix.marks[i][c]+=c>4?1e8:1});
        reject(v=>v.prefix.marks.splice(i,1));
        reject(v=>{v.prefix.marks[i]=v.prefix.marks[(i+6)%2048]});
      }
      for(const name of Object.keys(blank.prefix.description))reject(v=>{v.prefix.description[name]=null});
      reject(v=>{v.identity.context=1});
      reject(v=>{v.identity.observations[0][5]=0});
      reject(v=>{delete v.screen_records[105]});
      reject(v=>{
        const old=[0,25,20,3,28,23,15,10,5,18,13,8];
        for(let w of v.prefix.marks)w[1]=(old[w[0]%12]+Math.floor(w[0]/12))%30;
      });
      reject(v=>{for(const w of v.prefix.marks)w[1]=w[0]%30});
      reject(v=>{delete v.prefix});
      reject(v=>{v.prefix=null});
      reject(v=>{
        for(let j=0;j<6;j+=2){
          const row=v.segment.rows[j];row[9]=41000000;row[13]=row.slice(8,13).reduce((x,y)=>x+y,0);
        }
      });
      const t=b64(item.duration[0]),verdict=verify(t,null,d,key,r,true);
      same(verdict,item.duration[1]);A(verdict.duration_pass&&verdict.all_1800s);
      A.throws(()=>verify(t,null,d,key,{...r,source:'old'},true));rejected++;
    }else{
      A.equal(r.prefix,null);A.equal(d.ranked.length,5);A.equal(item.duration,null);
    }
  }
  console.log('R124 independent synthetic cases, rejected',rejected);
}
module.exports={trial};
