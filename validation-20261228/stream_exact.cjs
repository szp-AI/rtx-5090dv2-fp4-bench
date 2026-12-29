'use strict';
// Independent exact receipt and aggregate replay, with no Python runtime or accelerator.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict');
const crypto=require('node:crypto');
const digest=b=>crypto.createHash('sha256').update(b).digest();
const hex=b=>digest(b).toString('hex');
const join=(folder,file)=>path.join(folder,file);
const read=(folder,file)=>fs.readFileSync(join(folder,file));
const word=(num,n=8)=>{const x=Buffer.alloc(n);if(n===8)x.writeBigUInt64LE(BigInt(num));else x.writeUInt32LE(num);return x};
const canon=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const B=16711680,I=12552120,L=86080,N=16;
const ops=510n*128n*64n*2n*32768n*128n*2n,minimum=1800000000000n;
const exact=x=>Number.isSafeInteger(x)&&x>=0;
const approx=(a,b)=>assert(Number.isFinite(a)&&Math.abs(a-b)<1e-8);
function context(p,live,d){
  const labels=live?[p.id,d.mode==='host'?'CPU-only transport rehearsal':'RTX 5090 D v2, SM120a, 170 SM, 400 W setting',
    d.contract,[p.seed,p.nonce,I,p.wire],[p.host_source,p.native_source,'transform-v1',4177920],
    [L,d.mode,3,6,N,Number(minimum)],
    ['structured-R36/E2M1-UE8M0-4X/ordered-sparse-2of4/v1','RAW53_FP32_LE/1','SHOTLIST55_SHA256/1',
     'logical-sparse-FMA2/monotonic-host-all-in/16-per-batch/five-readers/v1']]:
    [p.id,'NO_GPU_SYNTHETIC_HOST_ONLY',p.native_source,[p.seed,p.nonce,I,p.wire],
     [p.host_source,'transform-v1',4177920],[L,p.period_ns,p.model_delay_ns,p.mode],
     [p.scope,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']];
  const buf=Buffer.concat([Buffer.from('CTX55/1\0'),...labels.map(x=>digest(canon(x))),word(L),word(N,4)]);
  assert.equal(buf.length,244);return digest(buf);
}
function frame(ctx,j,pairs){
  const a=Buffer.concat([Buffer.from('SHOTLIST55_SHA256/1\0'),ctx,word(j),word(j*N),word(N,4),word(N*B)]);
  const out=Buffer.alloc(1488);
  assert.equal(a.length,80);a.copy(out);
  for(let k=0;k<N;k++){
    let p=80+88*k;
    const [x,y]=pairs[k];
    assert.equal(x.length,32);assert.equal(y.length,32);
    word(j*N+k).copy(out,p);word(I).copy(out,p+8);x.copy(out,p+16);word(B).copy(out,p+48);y.copy(out,p+56);
  }
  return digest(out);
}
// Backward latest-start calculation, independent of the Python earliest-finish pass.
// Apply one millisecond plus one percent to a chain, not to every queued item.
function serial(rows){
  let start=null,upload=null;
  for(let j=rows.length-1;j>=0;j--){
    const row=rows[j];
    const end=101n*BigInt(row[4])+100000000n-100n*BigInt(row[9]);
    start=(start===null||end<start?end:start)-100n*BigInt(row[8]);
    upload=(upload===null||start<upload?start:upload)-100n*BigInt(row[7]);
    assert(upload>=101n*BigInt(row[1]),'serial timeline at row '+j);
  }
}
// Reverse scan with latest allowable endpoints on each of three streams.
// Scaled integer ticks match the original host window. A start-of-read
// timestamp belongs to the compute stream and need not follow prior reads.
function orderedDownloads(rows, relaxed=false) {
  const min = (a,b) => a===null || a>b ? b : a;
  const low = x => relaxed ? (x*99n>100000000n ? x*99n-100000000n : 0n) : 100n*x;
  let up=null, core=null, down=null;
  for (let i=rows.length-1; i>=0; --i) {
    const r=rows[i], w=BigInt(r[9]);
    down=min(down, 101n*BigInt(r[4])+100000000n);
    const latestStop=min(core, down-low(w));
    down=min(down, latestStop+(relaxed ? 101n*w+100000000n : 100n*w));
    core=latestStop-low(BigInt(r[8]));
    up=min(up,core)-low(BigInt(r[7]));
    if (up<101n*BigInt(r[1])) return false;
  }
  return true;
}
function requireOrderedDownloads(rows) {
  if (!orderedDownloads(rows))
    assert.fail(orderedDownloads(rows,true) ? 'download order: nominal' : 'download order: both');
}
// Replay the producer loop. Collect one item from a full queue after the
// submission guard, then drain any outstanding items in order.
function retirement(rows,doc=null){
  let head=0,ready=0;
  const take=t=>{
    const row=rows[head++];
    assert(row[4]>=ready && row[4]>=t,'receive before reference, comparison or guard');
    ready=row[5];
  };
  for(let k=0;k<rows.length;k++){
    if(k-head===3){
      let guard=0;
      if(doc!==null){
        const [stamp,n]=doc.checkpoints[19+k];
        assert(exact(stamp)&&exact(doc.origin_ns)&&(n===-1||exact(n)));
        const end=n===-1?stamp:doc.samples[n].sample_ns;
        assert(exact(end)&&end>=stamp);
        guard=end-doc.origin_ns;
      }
      take(guard);
    }
    ready=Math.max(ready,rows[k][3]);
  }
  while(head<rows.length)take(0);
}
// The base plan fixes the image and two transport manifests. Python also
// checks the source table, the external R61 controls and the preceding run.
function residency(d,frozen,pin){
  const host=d.mode==='host',tag='c8x64',arm=frozen.arms[tag];
  const image='2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2';
  assert.deepEqual([arm.image,arm.grid,arm.nt,arm.reg,arm.blocks],[image,1020,256,40,6]);
  const shared_bytes=d.contract.shared_bytes;
  const blocks=new Map([[0,6],[14336,6],[29696,3]]).get(shared_bytes);
  assert(blocks!==undefined);
  assert.deepEqual(d.contract,{tag,image,shared_bytes,blocks});
  assert.equal(d.plan,pin);
  assert.deepEqual(d.epochs.map(({plan,lock})=>({plan,lock})),frozen.input_controls);
  if(host){
    for(const key of ['capacity','launches','samples','checkpoints','controls','before','after'])
      assert(!Object.hasOwn(d,key));
    return;
  }
  const hash=/^[0-9a-f]{64}$/;
  assert.match(d.screen_file,hash);
  if(d.mode==='duration')assert.match(d.pilot_artifact,hash);
  assert.equal(d.capacity,blocks);
  assert.deepEqual(d.launches,{shared_bytes,blocks,calls:d.shots_saved+10,layout_calls:2});
}

// The producer synchronizes and checks each control before the next guard.
// Bound the device interval from the END of any actual sample, including a
// retry, through the start of the following guard. No control contributes work.
function controlTiming(d,n){
  assert(exact(n)&&d.checkpoints.length===n+27);
  assert(d.before.length===5&&d.after.length===5);
  const starts=[13,14,15,16,17,n+20,n+21,n+22,n+23,n+24];
  for(const [i,row] of [...d.before,...d.after].entries()){
    const j=starts[i],[stamp,id]=d.checkpoints[j],next=d.checkpoints[j+1][0];
    assert(id===-1||exact(id)&&id<d.samples.length);
    const exit=id===-1?stamp:d.samples[id].sample_ns;
    assert([stamp,next,exit,row[4]].every(exact)&&stamp<=exit&&exit<next);
    const span=BigInt(next)-BigInt(exit);
    assert(row[4]>0&&row[4]<1e9&&BigInt(row[4])<=span+span/100n+1000000n);
  }
}
function checkControls(d,arm){
  assert(exact(d.capacity)&&d.capacity>0&&d.capacity*arm.nt<=1536);
  const hash=/^[0-9a-f]{64}$/;
  const c=d.controls;
  assert.equal(c.device_run,false);
  assert(Array.isArray(c.samples)&&c.samples.length===9);
  assert(Array.isArray(c.seeds)&&c.seeds.length===9&&new Set(c.seeds).size===9);
  assert.equal(new Set(c.samples.map(s=>s.output_sha256)).size,9);
  assert.equal(new Set(c.samples.map(s=>JSON.stringify(s.input_sha256))).size,9);
  if(d.format==='dv2-contiguous-1'){
    for(const seed of c.seeds){
      assert(typeof seed==='string' && /^[1-9][0-9]{18,19}$/.test(seed));
      assert(BigInt(seed)>=2n**63n && BigInt(seed)<2n**64n);
    }
  }
  assert(Array.isArray(d.before)&&Array.isArray(d.after)&&d.before.length===5&&d.after.length===5);
  for(const [j,row] of [...d.before,...d.after].entries()){
    const k=j%9,v=c.samples[k],rounds=k===0?1:32768;
    assert.equal(v.rounds,rounds);assert.equal(v.words,4177920);assert.equal(v.errors,0);
    assert(Array.isArray(v.input_sha256)&&v.input_sha256.length===2);
    for(const value of [...v.input_sha256,v.output_sha256])assert.match(value,hash);
    assert(Array.isArray(row)&&row.length===5);
    assert.deepEqual(row.slice(0,4),[k,rounds,v.input_sha256,v.output_sha256]);
    assert(exact(row[4])&&row[4]>0&&row[4]<1e9);
  }
}
// Sweep backwards. The last window must contain a complete witness.
// The preceding witness must still fit when the later one first fits.
function covered(ranges,elapsed,width){
  let latestStart=elapsed-width;
  for(let j=ranges.length-1;j>=0;j--){
    const [a,b]=ranges[j];
    if(a<latestStart)return false;
    if(b<=width)return true;
    latestStart=b-width;
  }
  return false;
}
function progress(d,n){
  const from=d.checkpoints[18][1],to=d.checkpoints[n+19][1],t=d.origin_ns;
  assert(exact(from)&&exact(to)&&from+3<=to&&to<d.samples.length);
  assert(exact(t)&&exact(d.elapsed_ns)&&exact(d.before_join_ns)&&d.before_join_ns<=d.elapsed_ns);
  const watt=[],step=[],width=Math.min(60e9,d.elapsed_ns);
  let gap=t+d.elapsed_ns-d.samples[to].start_ns;
  for(let k=to;k>=from;k--){
    const s=d.samples[k],next=d.samples[k+1];
    assert(exact(s.start_ns)&&exact(s.sample_ns)&&s.start_ns<=s.sample_ns&&exact(s.delta_mJ));
    if(k<to){
      assert(next.start_ns>s.sample_ns&&s.delta_mJ<=next.delta_mJ);
      gap=Math.max(gap,next.sample_ns-s.start_ns);
    }
    if(k===to||k===from)continue;
    assert(t<=s.start_ns&&s.sample_ns<=t+d.before_join_ns);
    assert(Number.isFinite(s.W)&&s.W>=0);
    if(s.W>0)watt.push([s.start_ns-t,s.sample_ns-t]);
    if(k+1<to&&next.delta_mJ>s.delta_mJ)step.push([s.start_ns-t,next.sample_ns-t]);
  }
  assert(d.samples[from].sample_ns<=t&&d.samples[to].start_ns>=t+d.before_join_ns&&
         d.samples[to].sample_ns<=t+d.elapsed_ns&&gap<=1e9,'unresolved monitor interval');
  assert(covered(watt.reverse(),d.elapsed_ns,width),'missing interior power coverage');
  assert(covered(step.reverse(),d.elapsed_ns,width),'missing interior energy progress');
  return {max_gap_ns:gap,positive_reads:watt.length,energy_steps:step.length,
    interior_energy_mJ:d.samples[to-1].delta_mJ-d.samples[from+1].delta_mJ};
}
function inspect(folder,inputs){
  const meta=z.gunzipSync(read(folder,'run.json.gz')),d=JSON.parse(meta),host=d.mode==='host';
  const rel=z.gunzipSync(read(folder,'times.json.gz')),r=JSON.parse(rel),done=read(folder,'receipts.bin');
  const six=d.format==='dv2-six-1',resident=d.format==='dv2-residency-1';
  const manifest=read(__dirname,six?'../six/stream.json':'stream_plan.json');
  assert.equal(hex(manifest),six?'0bb79700c12b4afc6b6adc2525ed96f198947fe25f64296bf332fbdeede53f58':'026b48198432649d820859fcbca4f4bd1d1a1bf397c47959773ce3c47bddd170');
  const frozen=JSON.parse(manifest);
  assert(six||resident||d.format==='dv2-contiguous-1');assert.equal(d.complete,true);
  assert(!('synthetic' in d)&&!('exception_type' in d));
  if(resident)residency(d,frozen,hex(manifest));
  else{
    assert(!Object.hasOwn(d,'launches')&&!Object.hasOwn(d.contract,'shared_bytes')&&!Object.hasOwn(d.contract,'blocks'));
    if(!six&&d.contract.tag==='c8x64'){
      assert.deepEqual(d.contract,{tag:'c8x64',image:frozen.arms.c8x64.image});
      if(host)assert(!Object.hasOwn(d,'capacity'));
      else assert.equal(d.capacity,frozen.arms.c8x64.blocks);
    }
  }
  if(six){
    assert.equal(d.plan,hex(manifest));assert.deepEqual(d.sources,frozen.sources);
    for(const [file,hash] of Object.entries(frozen.sources))assert.equal(hex(read(path.dirname(__dirname),file)),hash);
    const base=read(__dirname,'stream_plan.json');
    assert.equal(hex(base),frozen.sources['validation-20261228/stream_plan.json']);
    assert.deepEqual(d.epochs.map(({plan,lock})=>({plan,lock})),JSON.parse(base).input_controls);
    if(!host){
      assert.match(d.screen_file,/^[0-9a-f]{64}$/);
      if(d.mode==='duration')assert.match(d.pilot_artifact,/^[0-9a-f]{64}$/);
      assert.deepEqual(d.controls,frozen.controls);assert.equal(d.capacity,4);
      assert.equal(d.before.length,5);assert.equal(d.after.length,5);
      for(const [j,row] of [...d.before,...d.after].entries()){
        const v=frozen.controls.samples[j%9];
        assert.deepEqual(row.slice(0,4),[j%9,v.rounds,v.input_sha256,v.output_sha256]);
        assert(exact(row[4])&&row[4]>0&&row[4]<1e9);
      }
    }
  }
  if(six||resident||d.mode==='duration')assert.equal(inputs.length,2);
  assert.equal(d.attempted_gpu,!host);assert(['host','pilot','duration'].includes(d.mode));
  assert.equal(d.contract.image,frozen.arms[d.contract.tag].image);
  assert.equal(d.receipts_sha256,hex(done));assert.equal(d.times_sha256,hex(rel));
  assert.equal(r.length,d.shots_saved);assert.equal(done.length,r.length*104);
  assert(r.length>0&&r.length%16===0&&r.length<=inputs.length*L&&inputs.length===d.epochs.length);
  const elapsed=BigInt(d.elapsed_ns);
  assert(exact(d.elapsed_ns)&&elapsed>0n);
  let offset=0,hits=0;
  const slice=n=>{const v=done.subarray(offset,offset+n);offset+=n;assert.equal(v.length,n);return v};
  const uniqueIn=new Set(),uniqueOut=new Set();
  for(let e=0;e<inputs.length;e++){
    const rec=d.epochs[e],q=inputs[e],p=read(q,'plan.json'),lock=JSON.parse(read(q,'lock.json'));
    const expected=read(q,'expected.bin'),plan=JSON.parse(p);
    assert.deepEqual(rec.plan,plan);assert.deepEqual(rec.lock,lock);
    assert.equal(hex(p),lock.plan);assert.equal(hex(expected),lock.manifest);
    if(six||resident||d.mode==='duration')assert.equal(frozen.main_manifests[e],lock.manifest);
    const base=context(plan,false,null),act=context(plan,true,d);
    assert.equal(act.toString('hex'),rec.context);assert.equal(base.toString('hex'),lock.context);
    const packed=crypto.createHash('sha256');
    assert.equal(expected.length,64*(L+L/N));
    for(let j=0;j<L/N;j++){
      const take=j*N+L*e<r.length;
      const target=[],actual=[],reference=[];
      let p0=j*1088;
      for(let k=0;k<N;k++){
        const x=expected.subarray(p0,p0+32),y=expected.subarray(p0+32,p0+64);p0+=64;
        uniqueIn.add(x.toString('hex'));uniqueOut.add(y.toString('hex'));target.push([x,y]);
        if(take){
          const a=slice(32),b=slice(32),c=slice(32);
          assert(a.equals(x)&&b.equals(y)&&c.equals(y));actual.push([a,b]);reference.push([a,c]);hits++;
        }
      }
      const bat=expected.subarray(p0,p0+32),oldRoot=expected.subarray(p0+32,p0+64);
      assert(oldRoot.equals(frame(base,j,target)));
      const next=frame(act,j,target);packed.update(next);
      if(take){
        assert(slice(32).equals(bat)&&slice(32).equals(bat));
        assert(slice(32).equals(frame(act,j,actual))&&slice(32).equals(frame(act,j,reference)));
      }
    }
    assert.equal(rec.expected_index_sha256,packed.digest('hex'));
  }
  assert.equal(uniqueIn.size,inputs.length*L);assert.equal(uniqueOut.size,inputs.length*L);
  assert.equal(offset,done.length);assert.equal(hits,r.length);
  let ev=0n,prev=0,got=0,verified=0;
  const mins=Array(30).fill(0);
  for(let j=0;j<r.length;j++){
    const row=r[j];
    assert.equal(row.length,10);assert(row.every(x=>exact(x)&&x<=d.elapsed_ns));
    const [a,b,c,u,v,g,f,up,kernel,down]=row;
    assert(prev<=a&&a<b&&b<=c&&c<=u&&u<=v&&v<=g&&g<=f&&f>=verified&&v>=got);
    if(j>=6)assert(a>=r[j-6][6]);if(j>=3)assert(a>=r[j-3][5]);
    if(host)assert.equal(up+kernel+down,0);
    else assert(up>0&&kernel>0&&down>0&&kernel<=v-b+1000000);
    prev=u;got=v;verified=f;ev+=BigInt(kernel);
    const bucket=Math.floor((f-1)/60000000000);if(bucket>=0&&bucket<30)mins[bucket]++;
  }
  assert(verified<=d.before_join_ns&&d.before_join_ns<=d.after_join_ns&&d.after_join_ns<=d.elapsed_ns);
  retirement(r,host?null:d);
  const counted=host?0n:ops*BigInt(hits);
  assert.equal(BigInt(meta.toString().match(/"logical_ops":([0-9]+)/)[1]),counted);
  assert.equal(d.score.words,4177920*hits);assert.equal(d.score.shots,hits);
  if(host){
    assert.equal(d.score.full_rate,null);assert.equal(d.score.event_rate,null);
  } else {
    checkControls(d,frozen.arms[d.contract.tag]);
    controlTiming(d,hits);
    serial(r);
    requireOrderedDownloads(r);
    if(six||resident||d.mode==='duration'){
      progress(d,hits);
      const a=d.checkpoints[18][1],b=d.checkpoints[19+hits][1];
      assert(exact(a)&&exact(b)&&a<b&&b<d.samples.length);
      assert(d.samples[b].delta_mJ>d.samples[a].delta_mJ&&d.samples.slice(a+1,b).some(s=>s.W>0));
    }
    approx(d.score.full_rate,Number(counted)/Number(elapsed)/1000);
    approx(d.score.event_rate,Number(counted)/Number(ev)/1000);
    assert.equal(d.score.rate_threshold,counted>=3352000n*elapsed);
    assert.equal(d.samples.length,d.checkpoints.filter(x=>x[1]>=0).length);
    assert.equal(d.checkpoints.length,hits+27);
    for(const x of d.samples){
      assert.equal(x.limit,400);assert.equal(x.enforced,400);assert(x.C<63&&x.compute<.5&&x.external<35&&!(x.flags&232));
    }
    assert(d.seen&&d.after_release&&d.final_check);
    if(d.mode==='duration'){
      assert(elapsed>=minimum&&BigInt(r.at(-4)[4])>=minimum&&BigInt(r.at(-20)[4])<minimum);
      assert.deepEqual(d.score.minute_shots,mins);
    }
  }
  return {mode:d.mode,inputs:uniqueIn.size,verified_shots:hits,groups:hits/N,words:hits*4177920,elapsed_ns:d.elapsed_ns,
    device_rate:host?null:d.score.full_rate,threshold:host?null:counted>=3352000n*elapsed};
}
if(require.main===module)console.log(inspect(process.argv[2],process.argv.slice(3)));
module.exports={inspect,progress,covered,serial,orderedDownloads,requireOrderedDownloads,retirement,controlTiming,checkControls};
