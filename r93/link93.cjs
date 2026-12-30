'use strict';
const fs=require('node:fs'),ok=require('node:assert/strict'),path=require('node:path'),c=require('node:crypto');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r83'))?'../r83':'../release/r83');
const read=k=>fs.readFileSync(path.join(root,k)),index=read('SHA256SUMS');
const sha=b=>c.createHash('sha256').update(b).digest('hex');
ok.equal(sha(index),'f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c');
for(let line of index.toString().trim().split('\n')){
   const [h,f]=line.split('  ');ok.equal(path.basename(f),f);ok.equal(sha(read(f)),h);
}
const prior=require(path.join(root,'link83.cjs')),g=require('./check93.cjs');
function verifyCaps(v){
   const a=v.base.matched;
   for(const row of v.confirmation.stages)ok.deepEqual(row.capacity_blocks,a);
}
function audit(b,v,fixture=false){
   ok(b.length>=2&&b.length<=4);ok.deepEqual(Object.keys(v).sort(),['base','confirmation','verdict']);
   const [x,y,...rest]=b,t=v.confirmation;
   prior.pair(x,y,v.base,fixture);
   const nominee=g.order(v.base.screen);
   ok.deepEqual(t.ranked_first,nominee);ok.equal(t.screen,sha(y));
   ok.equal(t.new_speed_claim,false);ok.equal(t.stages.length,rest.length);
   let pass=true,prev=null;
   for(let [i,item] of rest.entries()){
      const doc=t.stages[i],phase=['matched','drawn'][i];
      ok(pass);g.review(item,doc,phase,nominee,sha(y),prev,fixture);
      prev=sha(item);pass=doc.passes;
   }
   const eligible=b.length===4&&pass;
   ok.equal(t.eligible_long,eligible);verifyCaps(v);
   ok.deepEqual(v.verdict,{nominee,captures:b.length,capacities_checked:(b.length-1)*24,eligible,long_measurement:null});
   return v.verdict;
}
if(require.main===module){
   const args=process.argv.slice(2),v=JSON.parse(fs.readFileSync(0));
   if(args.length===1&&args[0]==='--pipe'){
      ok.equal(v.fixture,true);
      const b=v.records.map(t=>Buffer.from(t,'base64'));
      const y=audit(b,v.report,true);ok(y.eligible&&b.length===4);
      let n=0;
      for(let [i,row] of v.report.confirmation.stages.entries()){
         ok.throws(()=>g.review(b[i+2],row,row.stage,y.nominee,row.screen,row.previous));
         n++;
         for(let width in row.capacity_blocks)for(let tag in row.capacity_blocks[width]){
            row.capacity_blocks[width][tag]++;
            try{ok.throws(()=>verifyCaps(v.report));n++}finally{row.capacity_blocks[width][tag]--}
         }
      }
      ok.equal(n,50);
      console.log('Synthetic four-step checks, rejected mutations and marked inputs',n);
   }else{
      ok(args.length>=2&&args.length<=4);
      console.log(audit(args.map(f=>fs.readFileSync(f)),v));
   }
}
module.exports={audit};
