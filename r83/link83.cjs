'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict'),z=require('node:zlib'),c=require('node:crypto');
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r97'))?'..':'../release');
const read=k=>fs.readFileSync(path.join(root,'r97',k)),index=read('SHA256SUMS');
const sha=q=>c.createHash('sha256').update(q).digest('hex');
ok.equal(sha(index),'965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb');
for(let line of index.toString().trim().split('\n')){
   const [h,f]=line.split('  ');ok.equal(f,path.basename(f));ok.equal(sha(read(f)),h);
}
const witness=require(path.join(root,'r97/check97.cjs')),screen=require('./check83.cjs');
function map(proof,q=witness.q,p=screen.plan()){
   const out=Object.fromEntries(p.nt.map(n=>[n,{}]));
   let n=0;
   for(let [i,[k,g,t]] of q.configurations.entries()){
      if(!p.tags.includes(k))continue;
      const a=p.arms[k],limit=proof.capacity[i];
      ok.deepEqual(q.identity[k],[a.grid,a.nt,a.reg,a.image,a.width]);
      ok(Number.isSafeInteger(limit)&&limit*170>=g&&g>0);
      const widths=p.controls.includes(k)?p.nt:[t];
      for(let width of widths){
         ok.deepEqual([g,t],p.controls.includes(k)?[a.grid,a.nt]:[130560/width,width]);
         ok(!Object.hasOwn(out[width],k));
         out[width][k]=limit;
      }
      n++;
   }
   ok.equal(n,20);
   for(let r of Object.values(out))ok.equal(Object.keys(r).length,8);
   return out;
}
function match(a,v){
   ok.deepEqual(a,v.matched);ok.deepEqual(a,v.screen.capacity_blocks);
}
function pair(x,y,v,fixture=false){
   ok.deepEqual(Object.keys(v).sort(),['long_result','matched','screen','witness']);
   witness.assess(x,v.witness,fixture);
   screen.assess(y,v.screen,fixture);
   const caps=map(JSON.parse(z.gunzipSync(x)));
   match(caps,v);
   ok.equal(v.long_result,null);
   return caps;
}
if(require.main===module){
   const args=process.argv.slice(2),v=JSON.parse(fs.readFileSync(0));
   if(args.length===1&&args[0]==='--pipe'){
      ok.equal(v.fixture,true);
      const x=Buffer.from(v.witness,'base64'),y=Buffer.from(v.screen,'base64');
      const a=pair(x,y,v.report,true);
      ok.throws(()=>witness.assess(x,v.report.witness));ok.throws(()=>screen.assess(y,v.report.screen));
      const proof=JSON.parse(z.gunzipSync(x)),spec=screen.plan();let failures=0;
      for(let size of spec.nt)for(let k of spec.tags){
         const other=structuredClone(a);other[size][k]++;
         ok.throws(()=>match(a,{matched:a,screen:{capacity_blocks:other}}));failures++;
      }
      for(let k of spec.tags)for(let field of ['grid','nt','reg','image','width']){
         const q=structuredClone(spec);q.arms[k][field]=0;
         ok.throws(()=>map(proof,witness.q,q));failures++;
      }
      for(let [i,[k]] of witness.q.configurations.entries())if(spec.tags.includes(k)){
         const q=structuredClone(proof);q.capacity[i]=0;
         ok.throws(()=>map(q));failures++;
      }
      ok.equal(failures,84);
      console.log('Fixture only. Rejected altered mappings and marked inputs',failures+2);
   }else{
      ok.equal(args.length,2);
      pair(fs.readFileSync(args[0]),fs.readFileSync(args[1]),v);
   }
}
module.exports={map,pair};
