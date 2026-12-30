'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict'),crypto=require('node:crypto');
const base=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r110'))?'../r110':'../release/r110');
const read=k=>fs.readFileSync(path.join(base,k)),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const raw=read('SHA256SUMS');
ok.equal(sha(raw),'e610fd74e7810b2a6472c292ac52646546b9e97f727996a4b6e12f2a7943841c');
for(let ln of raw.toString().trim().split('\n')){
   const [h,k]=ln.split('  ');ok.equal(k,path.basename(k));ok.equal(sha(read(k)),h);
}
const old=require(path.join(base,'check110.cjs')),audit=require('./check111.cjs');
function verify(b,v,fixture=false){
   old.replay(b,v.clocks,fixture);
   const d=JSON.parse(z.gunzipSync(b)),prior=v.clocks.result,cap=d.probe_capacity.paired[2],measures=[];
   ok.equal(cap,6);
   for(let [i,t] of d.rows.entries())if(t.markers!==null){
       const x=prior.checks[measures.length];ok.equal(x.ordinal,i);
       let a=null;
       try{a=audit.measure(t.markers,2,cap)}
       catch(e){
          if(!(e instanceof RangeError&&['common warp window','contraction preserves order'].includes(e.message)))throw e;
       }
       let q=null;
       if(a){
          q={};
          for(let k of ['inner','outer']){
             let u=a[k],m=u.metrics;
             q[k]={peak:m.envelope.peak,live_slots:m.warp.peak,all_start_slots:u.simultaneous_start.peak,
                block_first_end:m.through_first_end.peak,largest_overlap_ns:m.envelope.longest_ns};
          }
       }
       measures.push([i,t.phase,t.tag,x.joint_eligible,q]);
   }
   const unclassified=measures.filter(x=>x[4]===null).length;ok.equal(measures.length,148);
   ok.deepEqual(v.overlap,{source:sha(b),capacity_blocks:cap,capacity_warps:2*cap,measures,unclassified,
        pm_counts:[prior.permitted_pm,prior.robust],residency_claim:false});
   return [measures.length,unclassified];
}
if(require.main===module){
   const [src]=process.argv.slice(2),v=JSON.parse(fs.readFileSync(0));
   if(src==='--pipe'){
      ok.equal(v.fixture,true);
      const b=Buffer.from(v.source,'base64');
      ok.throws(()=>verify(b,v));
      console.log('Synthetic only, marked launches and exclusions',verify(b,v,true));
   }else console.log('Marked rows and exclusions',verify(fs.readFileSync(src),v));
}
module.exports={verify};
