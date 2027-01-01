'use strict';
// Rebuild the complete launch argument layout from a separately reconstructed sequence.
// No driver, pointers, power measurements, timing output or account operations.
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto');
const dir=fs.existsSync(path.join(__dirname,'six_dual.cjs'))?__dirname:path.join(__dirname,'../public');
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const words=510*128*64,pad=16384,size=words*4+2*pad;
function compute(mode){
 const {plan,seq,id}=require(path.join(dir,mode+'_dual.cjs')).build();
 const frames=new Set,variants=new Map,images=new Set,parts=[],trace=[];
 for(const [i,row]of seq.entries()){
    const [phase,input,side,tag,n]=row;
    const key=tag==='q0_repeat'?'q0':tag;
    const arm=plan.arms[key];a(arm);frames.add(input);images.add(arm.image);variants.set(key,arm.nt);
    a.equal(arm.grid*arm.nt/32*(key==='q0'?16:6),510*64);
    a.equal(phase==='layout',input===0);
    const block=Math.trunc(i/512);parts[block]=(parts[block]??0)+n;
    for(let launch=0;launch<n;launch++){
      const offset=pad+size*launch;
      a(offset+words*4+pad<=4*size);
      trace.push([i,key,input,launch,input===0?1:32768,arm.grid,arm.nt,offset])
    }
 }
 a.equal(variants.size,Object.keys(plan.arms).length);
 a.equal(trace.length,plan.exposure.launches);a.equal(trace.length*words,plan.exposure.verified_words);
 a.deepEqual([...frames].sort((x,y)=>x-y),Array.from({length:frames.size},(_,i)=>i));
 return {id,inputs:frames.size,arms:variants.size,images:images.size,calls:trace.length,
   transfers:frames.size*2,guards:2*seq.length+1,read_bytes:trace.length*size,words:trace.length*words,
   trace:digest(trace),parts,rejected:5*4+1+5};
}
function check(doc){
 const both={schema:'cpu-dispatch-1',gpu_runs:0,observation:null,cases:{six:compute('six'),mosaic:compute('mosaic')}};
 a.deepEqual(doc,both);
 for(const mode of ['six','mosaic']){
   for(const field of ['id','trace','calls','words','guards','read_bytes','images','arms','rejected','inputs','parts','transfers']){
      const copy=structuredClone(doc);const k=copy.cases[mode];
      if(Array.isArray(k[field]))k[field][0]++;
      else k[field]+=1;
      a.throws(()=>a.deepEqual(copy,both));
   }
 }
 return both.cases
}
if(require.main===module){
 const v=check(JSON.parse(fs.readFileSync(path.join(__dirname,'fp_route.json'))));
 console.log('CPU dispatch only',v.six.calls+v.mosaic.calls,'planned calls, 24 invalid summaries refused')
}
module.exports={compute,check};
