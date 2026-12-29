'use strict';
// Rebuild the signed output including both batch-level and per-shot records.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const here=__dirname,base=fs.existsSync(path.join(here,'../r40'))?path.resolve(here,'..'):path.resolve(here,'../release');
const H=b=>crypto.createHash('sha256').update(b).digest(),text=b=>H(b).toString('hex');
const tags=[
 ['c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70','f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'],
 ['a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20','0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39']];
const distinct=86080,words=4177920,src=12552120,dst=4*words;
function bytes(n,count=8){
 const b=Buffer.alloc(count);if(count===8)b.writeBigUInt64LE(BigInt(n));else b.writeUInt32LE(n);return b;
}
function domain(v){
 return H(Buffer.concat([Buffer.from('CTX55/1\0'),...v.map(f=>H(JSON.stringify(f))),bytes(distinct),bytes(16,4)]));
}
function replay(doc,files){
 const k=doc.receipts.matched_shot_pairs,m=doc.mode;
 a(['pilot','duration'].includes(m));a(Number.isSafeInteger(k)&&k>0&&k<=172160&&k%16===0);
 a.deepEqual(doc.receipts,{checked_words:k*words,controls_separate:true,matched_batches:k/16,matched_shot_pairs:k,
    precommitted:172160,unique_inputs:k,unique_outputs:k});
 const ledger=crypto.createHash('sha256'),inputs=new Set(),outputs=new Set();let size=0;
 for(const [id,f] of [path.join(here,'plan0.json'),path.join(base,'r40/plan.json')].entries()){
    const spec=fs.readFileSync(f),raw=fs.readFileSync(files[id]);a.deepEqual([text(spec),text(raw)],tags[id]);
    const p=JSON.parse(spec);a.equal(raw.length,distinct*68);
    const wire=[p.seed,p.nonce,src,p.wire];
    const old=domain([p.id,'NO_GPU_SYNTHETIC_HOST_ONLY',p.native_source,wire,[p.host_source,'transform-v1',words],
       [distinct,p.period_ns,p.model_delay_ns,p.mode],[p.scope,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']]);
    const current=domain([p.id,'RTX 5090 D v2, SM120a, 170 SM, 400 W setting',
       {image:'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30',tag:'q0'},wire,
       [p.host_source,p.native_source,'transform-v1',words],[distinct,m,3,6,16,1800e9],
       ['structured-R36/E2M1-UE8M0-4X/ordered-sparse-2of4/v1','RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','logical-sparse-FMA2/monotonic-host-all-in/16-per-batch/five-readers/v1']]);
    const prefix=Buffer.from('SHOTLIST55_SHA256/1\0');
    for(let off=0,j=0;off<raw.length;off+=1088,j++){
        const b=raw.subarray(off,off+1088),want=id*distinct+16*j<k;
        const parts=[bytes(j),bytes(j*16),bytes(16,4),bytes(dst*16)];
        for(let t=0;t<16;t++){
           const x=b.subarray(64*t,64*t+32),y=b.subarray(64*t+32,64*t+64);
           inputs.add(x.toString('hex'));outputs.add(y.toString('hex'));
           parts.push(bytes(j*16+t),bytes(src),x,bytes(dst),y);
           if(want){ledger.update(x).update(y).update(y);size+=96}
        }
        const frame=ctx=>H(Buffer.concat([prefix,ctx,...parts]));
        a(frame(old).equals(b.subarray(-32)));
        if(want){
          const f=frame(current),ref=b.subarray(-64,-32);
          ledger.update(ref).update(ref).update(f).update(f);size+=128;
        }
    }
 }
 a.equal(inputs.size,172160);a.equal(outputs.size,172160);a.equal(size,104*k);
 a.equal(ledger.digest('hex'),doc.receipt_sha256);return {matched:k,frames:k/16,recreated_bytes:size};
}
module.exports={replay};
if(require.main===module){
 a.equal(process.argv.length,5);
 console.log('Expected receipts checked',replay(JSON.parse(fs.readFileSync(process.argv[2])),process.argv.slice(3)));
}
