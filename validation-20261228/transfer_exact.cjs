'use strict';
// Scores every 64-shot block in both directions. The optional private files
// allow an independent match against fixed per-shot and per-group receipts.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const assert=require('node:assert/strict'),base=__dirname;
const hex=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const file=(d,k)=>fs.readFileSync(path.join(d,k));
const json=k=>JSON.parse(file(base,k+'.json'));
const seq=n=>Array.from({length:n},(_,k)=>k);
const integer=x=>Number.isSafeInteger(x)&&x>=0;
const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
 Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const spec=json('transfer_plan'),seal=hex(canonical(spec));
const ops=70093866270720n,arms=['memset','replica','host','device'];
const seeds=[0,1,1,0,1,0,0,1],turns=[0,3,2,1,1,2,3,0];
function pathAt(i,j){
 const k=Math.min(j,31-j),row=Math.floor(k/4),cell=k%4;
 return arms[(turns[i]+row+[0,1,3,2][cell])%4]
}
const paths=seq(8).map(i=>seq(32).map(j=>pathAt(i,j)));
assert.equal(spec.minimum_pct,.5);assert.equal(spec.total,16384);
assert.equal(spec.inputs,4096);assert.equal(spec.block,64);assert.equal(spec.unscored_per_block,16);
assert.equal(spec.tag,'q0');assert.equal(spec.claim,null);assert.equal(spec.version,1);
assert.equal(spec.image,json('stream_plan').arms.q0.image);
assert.deepEqual(spec.orders,paths);assert.deepEqual(spec.session_epochs,seeds);
for(const [f,v] of Object.entries(spec.bindings)){
 assert(/^[a-z0-9_]+\.(py|json)$/.test(f));assert.equal(hex(file(base,f)),v)
}
for(const j of seq(32))for(const arm of arms){
 const ids=seq(8).filter(i=>paths[i][j]===arm);
 assert.equal(ids.length,2);assert.equal(ids[0]+ids[1],7);
 assert.equal(seeds[ids[0]]+seeds[ids[1]],1);
}
const add=a=>a.reduce((x,y)=>x+y,0);
function analyze(d){
 assert.equal(d.contract,seal);assert.equal(d.duration_claim,null);assert.equal(d.records.length,8);
 assert(integer(d.max_gap_ns)&&d.max_gap_ns>0&&integer(d.sensor_queries)&&d.sensor_queries>=16);
 assert.equal(d.uninterrupted_telemetry,d.max_gap_ns<=1e9);
 const cells=[];
 d.records.forEach((r,i)=>{
   const {elapsed_ns:w,compute_span_ns:s,last_join_ns:b,segments}=r;
   assert([w,s,b].every(integer)&&s>0&&w>0&&w<160e9&&s<=w+1e6);
   assert.equal(segments.length,32);
   assert.equal(add(segments.map(y=>y[0]))+b,w);
   assert(Math.abs(add(segments.map(y=>y[1]+y[2]))-s)<7144000);
   for(const [j,y] of segments.entries()){
      assert.equal(y.length,10);assert(y.every(integer));
      for(const ix of [0,1,3,4])assert(y[ix]>y[ix+5]&&y[ix+5]>0);
      assert(y[2]>=y[7]&&y[1]+y[2]<=y[0]+1e9&&y[6]+y[7]<=y[5]+1e9);
      cells.push({i,j,y,seed:seeds[i],arm:paths[i][j]})
   }
 });
 const rates=(a,filter=()=>true,full=false)=>{
   const selected=cells.filter(x=>x.arm===a&&filter(x));
   assert(selected.length>0);
   const n=selected.length*(full?64:48);
   const [w,t,g,b,h]=seq(5).map(k=>add(selected.map(x=>x.y[k+(full?0:5)])));
   const amount=Number(BigInt(n)*ops);
   return {launches:n,tops:amount/(1000*w),compute_tops:amount/(1000*t),gap_us:g/(1000*n),
    recorded_prep_us:b/(1000*n),recorded_return_us:h/(1000*n),ms_per_receipt:w/(1e6*n),elapsed_ns:w}
 };
 const stats={};
 for(const a of arms){
   function gain(f,full){
     const ctrl=rates(arms[0],f,full),alt=rates(a,f,full);
     assert.equal(alt.launches,ctrl.launches);
     return 100*(ctrl.elapsed_ns-alt.elapsed_ns)/alt.elapsed_ns
   }
   stats[a]={combined:rates(a),untrimmed:rates(a,undefined,true),gain:gain(),untrimmed_gain:gain(undefined,true),
    input:seq(2).map(k=>gain(x=>x.seed===k)),rounds:seq(8).map(k=>gain(x=>x.i===k)),
    halves:[gain(x=>x.j<16),gain(x=>x.j>=16)]};
 }
 const fields=t=>[t.gain,t.untrimmed_gain,...t.input,...t.halves];
 const threshold=Math.max(.5,...fields(stats.replica).map(Math.abs));
 const candidates=[];
 for(const a of ['device','host']){
    const t=stats[a];
    t.signal=fields(t).every(x=>x>threshold)&&t.rounds.filter(x=>x>0).length>6&&d.uninterrupted_telemetry;
    if(t.signal)candidates.push(a)
 }
 candidates.sort((x,y)=>stats[y].gain-stats[x].gain);
 return {shots:16384,distinct:4096,checked_words:4177920*16384,stats,threshold,
            retest:candidates[0]??null,device_pass:null}
}
function replay(doc,dir,refs){
 const checks=require('./stream_exact.cjs');
 const d=JSON.parse(z.gunzipSync(file(dir,'run.json.gz'))),buf=file(dir,'receipts.bin');
 assert(d.complete&&d.verified_constants);assert.equal(d.format,'buffer-crossover-1');
 assert.deepEqual(d.contract,{tag:'q0',image:spec.image});assert.equal(d.binding,seal);
 assert.equal(buf.length,104*16384);assert.equal(hex(buf),d.receipts_sha256);
 assert.equal(refs.length,2);assert.equal(d.runs.length,8);assert.equal(d.epochs.length,2);
 assert.equal(d.samples.length,d.checkpoints.filter(r=>r[1]>=0).length);
 assert.equal(d.checkpoints.length,18+8*2050+7);
 const times=d.samples.slice(d.checkpoints[18][1],d.checkpoints[18+8*2050-1][1]+1);
 assert.equal(doc.sensor_queries,times.length);
 assert(times.every(x=>x.C<63&&x.limit===400&&x.enforced===400&&!(x.flags&232)));
 assert.equal(doc.max_gap_ns,Math.max(...times.slice(1).map((s,k)=>s.sample_ns-times[k].start_ns)));
 const distinct=new Set();
 const encoded=refs.map((ref,index)=>{
    const p=file(ref,'plan.json'),lock=JSON.parse(file(ref,'lock.json')),plan=JSON.parse(p);
    const fixed=file(ref,'expected.bin');
    assert.deepEqual(d.epochs[index].lock,lock);assert.deepEqual(d.epochs[index].plan,plan);
    assert.equal(lock.plan,hex(p));assert.equal(lock.manifest,hex(fixed));
    assert.equal(hex(fixed),spec.manifests[index]);assert.equal(fixed.length,1088*5380);
    const ctx=checks.context(plan,true,{contract:d.contract,mode:'pilot'});
    assert.equal(ctx.toString('hex'),d.epochs[index].context);
    const expected=[];
    for(let j=0;j<128;j++){
       const pairs=[];
       const start=j*1088;
       for(let k=0;k<16;k++){
          const pos=start+k*64;
          const a=fixed.subarray(pos,pos+32),b=fixed.subarray(pos+32,pos+64);
          distinct.add(a.toString('hex'));pairs.push([a,b]);expected.push(a,b,b);
       }
       const ref=fixed.subarray(start+1024,start+1056),root=checks.frame(ctx,j,pairs);
       expected.push(ref,ref,root,root);
    }
    return Buffer.concat(expected)
 });
 assert.equal(distinct.size,4096);
 for(const [i,episode] of d.runs.entries()){
    const {rows,gaps,mode,rotation,epoch,origin_ns,elapsed_ns}=episode;
    assert.equal(epoch,seeds[i]);assert.equal(rotation,turns[i]);assert.equal(mode,'pilot');
    assert.deepEqual(episode.route,paths[i]);assert.equal(rows.length,2048);
    assert.equal(gaps.length,2048);assert.equal(gaps[0],0);assert(gaps.every(integer));
    const payload=buf.subarray(i*2048*104,(i+1)*2048*104);
    assert.equal(episode.receipts,hex(payload));assert(payload.equals(encoded[epoch]));
    assert(rows.at(-1)[6]<=episode.before_join_ns&&episode.before_join_ns<=episode.after_join_ns&&episode.after_join_ns<=elapsed_ns);
    const start=18+i*2050;
    checks.fifo(rows,{origin_ns,samples:d.samples,checkpoints:d.checkpoints.slice(start-18,start+2050)});
    checks.schedule(rows,elapsed_ns);
    const cells=seq(32).map(()=>Array(10).fill(0));
    for(const [k,row] of rows.entries()){
       const [a,b,c,u,v,g,f,prep,t,down]=row,pre=k?rows[k-1]:null;
       assert(row.length===10&&row.every(x=>integer(x)&&x<=elapsed_ns));
       assert((pre?pre[3]:0)<=a&&a<b&&b<=c&&c<=u&&u<=v&&v<=g&&g<=f&&prep>0&&t>0&&down>0);
       if(pre)assert(v>=pre[4]&&f>=pre[6]&&gaps[k]+t+pre[8]<=v-pre[1]+2000000);
       if(k>=3)assert(rows[k-3][5]<=a);
       if(k>=6)assert(rows[k-6][6]<=a);
       const obs=[f-(pre?pre[6]:0),t,gaps[k],prep,down],col=cells[k>>6];
       for(let r=0;r<5;r++){col[r]+=obs[r];if((k&63)>=16)col[r+5]+=obs[r]}
    }
    assert.deepEqual(doc.records[i],{segments:cells,elapsed_ns,compute_span_ns:episode.compute_span_ns,
      last_join_ns:elapsed_ns-rows.at(-1)[6]});
 }
}
function run(){
 if(process.argv[2]==='--fixtures'){
   const fixtures=JSON.parse(fs.readFileSync(0));
   assert(fixtures.length>2);
   for(const [data,answer] of fixtures)assert.deepEqual(analyze(data),answer);
   const test=fixtures[0][0];
   for(const corrupt of [d=>d.records[1].segments[5][3]=0,d=>d.records[2].last_join_ns++,
     d=>d.max_gap_ns=2e9,d=>d.contract='x',d=>d.duration_claim=true,d=>d.records.pop()]){
       const q=structuredClone(test);corrupt(q);assert.throws(()=>analyze(q))
   }
   console.log('Buffer fixtures',fixtures.length,'rejected 6 corruptions');return
 }
 const data=json('transfer_summary'),score=analyze(data);
 if(process.argv[2])replay(data,process.argv[2],process.argv.slice(3,5));
 if(process.argv[5])assert.deepEqual(score,JSON.parse(fs.readFileSync(process.argv[5])));
 console.log({shots:score.shots,distinct:score.distinct,retest:score.retest,threshold:score.threshold,
    gain:Object.fromEntries(arms.map(t=>[t,score.stats[t].gain]))});
}
if(require.main===module)run();
module.exports={analyze,replay};

