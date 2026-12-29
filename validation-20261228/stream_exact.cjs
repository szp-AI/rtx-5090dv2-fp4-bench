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
function schedule(r,elapsed){
  // Traverse constraints in the opposite direction to the forward Python pass.
  const lb=x=>{assert(exact(x)&&x>0&&x<1e9);const n=999n*BigInt(x)-2000000n;return n<0n?0n:n};
  const min=(a,b)=>a<b?a:b;
  let last=BigInt(elapsed+1000000)*1000n,upload=last,down=last,total=0n;
  for(let j=r.length-1;j>=0;j--){
    const [,start,,,received,,,up,kernel,read]=r[j];
    down=min(down,BigInt(received+1000000)*1000n);
    const finish=min(last,down-lb(read));
    down=min(down,finish+1001n*BigInt(read)+2000000n);
    last=finish-lb(kernel);
    upload=min(upload,last)-lb(up);
    assert(upload>=BigInt(start)*1000n,'impossible single stream');
    total+=BigInt(kernel);
  }
  assert(total*999n-BigInt(r.length)*2000000n<=BigInt(elapsed+1000000)*1000n);
  return total
}
function checkpointEnd(d,k){
  const [stamp,j]=d.checkpoints[k];assert(exact(stamp)&&Number.isSafeInteger(j)&&j>=-1&&j<d.samples.length);
  return j===-1?stamp:d.samples[j].sample_ns
}
function fifo(rows,d=null){
  const n=rows.length;
  let last=0;
  for(let k=3;k<n+3;k++){
    const r=rows[k-3];
    last=Math.max(last,rows[Math.min(k,n)-1][3]);
    if(k<n){
      if(d)last=Math.max(last,checkpointEnd(d,19+k)-d.origin_ns);
      assert(r[5]<=rows[k][0])
    }
    assert(r[4]>=last,'impossible host receive order');
    last=r[5]
  }
}
function controls(d,n,nt,reg){
  assert(exact(d.capacity)&&d.capacity>0&&d.capacity<=32&&d.capacity*nt<=1536);
  assert(exact(reg)&&reg>0&&reg<=255&&d.capacity<=Math.floor(65536/(nt*reg)));
  const m=d.controls,q=m.samples;
  assert.equal(m.device_run,false);
  assert.equal(m.seeds.length,9);assert.equal(new Set(m.seeds).size,9);
  for(const s of m.seeds){
    assert(typeof s==='string'&&/^[1-9][0-9]{18,19}$/.test(s));
    assert(BigInt(s)>=2n**63n&&BigInt(s)<2n**64n)
  }
  assert.equal(q.length,9);
  assert.equal(new Set(q.map(x=>canon(x.input_sha256))).size,9);
  assert.equal(new Set(q.map(x=>x.output_sha256)).size,9);
  assert.equal(d.before.length,5);assert.equal(d.after.length,5);
  const order=d.before.concat(d.after);
  for(let i=0;i<10;i++){
    const [index,reps,inputs,out,ns]=order[i],k=i<5?13+i:15+n+i,t=q[index];
    assert.equal(index,i%9);assert.equal(reps,index===0?1:32768);
    assert.equal(reps,t.rounds);assert.equal(t.words,4177920);assert.equal(t.errors,0);
    assert.equal(inputs.length,2);assert([...inputs,out].every(h=>typeof h==='string'&&/^[0-9a-f]{64}$/.test(h)));
    assert.deepEqual(inputs,t.input_sha256);assert.equal(out,t.output_sha256);
    const span=d.checkpoints[k+1][0]-checkpointEnd(d,k);
    assert(exact(ns)&&ns>0&&ns<1e9&&span>0&&ns*999<=1000*(span+1e6)+2e6)
  }
}
function gapBound(v,finish){
  assert(v.length>=2&&exact(finish));
  let max=finish-v.at(-1).start_ns;
  assert(max>=0&&v.at(-1).sample_ns<=finish);
  for(let j=0;j<v.length;j++){
    let x=v[j],q=[x.start_ns,x.e0_ns,x.e1_ns,x.sample_ns,x.delta_mJ];
    assert(q.every(exact)&&q[0]<=q[1]&&q[1]<=q[2]&&q[2]<=q[3]);
    if(j){
      const y=v[j-1];
      assert(q[0]>y.sample_ns&&q[4]>=y.delta_mJ);
      max=Math.max(max,q[3]-y.start_ns)
    }
  }
  return max
}
function guard(d,r){
  const tail=19+r.length,head=18;
  const force=new Set([head,tail,tail+6,tail+7]);
  let at=-1e9,read=0,end=0;
  assert(exact(d.end_ns)&&d.end_ns>0&&d.end_ns<2200e9);
  assert(exact(d.origin_ns)&&d.samples[0].delta_mJ===0);
  d.checkpoints.forEach(([ts,index],i)=>{
    assert(exact(ts)&&ts>=end&&ts<=d.end_ns);
    const due=i<13||force.has(i)||ts-at>=205000000;
    assert.equal(index,due?read:-1);
    end=ts;
    if(due){
      const s=d.samples[read++];at=ts;assert.equal(s.start_ns,ts);end=s.sample_ns;
      assert(exact(end)&&end>=ts&&end<=d.end_ns)
    }
    if(i>head&&i<tail){
      const k=i-head-1;
      assert(d.origin_ns+(k?r[k-1][3]:0)<=ts&&end<=d.origin_ns+r[k][0])
    }
  });
  assert.equal(read,d.samples.length);
  const from=d.checkpoints[head][1],to=d.checkpoints[tail][1];
  const finish=d.origin_ns+d.elapsed_ns;
  assert(d.samples[from].sample_ns<=d.origin_ns&&finish<=d.checkpoints[tail+1][0]);
  assert(d.origin_ns+d.after_join_ns<=d.samples[to].start_ns);
  return gapBound(d.samples.slice(from,to+1),finish)
}
function clientEvidence(d){
  const evidence=d.gpu_clients;
  assert.deepEqual(Object.keys(evidence).sort(),['policy','records','source']);
  assert.equal(evidence.policy,'nvml-compute-graphics-and-pdh/2');
  assert.equal(evidence.source,d.sources['client_watch.py']);
  assert(evidence.records.length===d.samples.length&&d.samples.length>12);
  let known=0,engines=0,own=0;
  for(const [i,q] of evidence.records.entries()){
    assert(q.length===8&&q.every(v=>Number.isSafeInteger(v)&&v>=0));
    const [j,c,p,m,t,me,e,hits]=q;
    assert(j===i&&p===c&&c===(d.samples[i].retry_bad?2:1)&&hits===0);
    assert(e>0&&e>=engines&&me<=1&&t>=known&&t>=m&&t-known<=p*m);
    known=t;engines=e;own+=me;
  }
  assert(own>0);
}
function counterEvidence(d){
  const raw=d.pdh_pair;
  assert.deepEqual(Object.keys(raw).sort(),['reads','schema','source']);
  assert.equal(raw.schema,'paired-pdh/1');
  assert.equal(raw.source,d.sources['pdh_pair.py']);
  let pos=0;
  for(const [i,v] of d.samples.entries()){
    let elapsed=0;
    for(let t=0;t<(v.retry_bad?2:1);t++){
      const row=raw.reads[pos++];
      assert(row.length===5&&row.every(x=>Number.isSafeInteger(x)&&x>=0));
      const [k,a,b,n,dt]=row;
      assert(k===i&&n>=Math.max(a,b)&&n<=a+b&&n>0&&n<1000000&&dt>0&&dt<250000000);
      elapsed+=dt;
    }
    assert(elapsed<=v.sample_ns-v.start_ns);
  }
  assert(pos>0&&pos===raw.reads.length);
}
function inspect(folder,inputs){
  const meta=z.gunzipSync(read(folder,'run.json.gz')),d=JSON.parse(meta),host=d.mode==='host';
  const rel=z.gunzipSync(read(folder,'times.json.gz')),r=JSON.parse(rel),done=read(folder,'receipts.bin');
  const rawPlan=read(__dirname,'stream_plan.json'),frozen=JSON.parse(rawPlan);
  assert.equal(hex(rawPlan),'026b48198432649d820859fcbca4f4bd1d1a1bf397c47959773ce3c47bddd170');
  assert.equal(d.format,'dv2-contiguous-1');assert.equal(d.complete,true);
  assert.equal(d.attempted_gpu,!host);assert(['host','pilot','duration'].includes(d.mode));
  assert.equal(d.contract.image,frozen.arms[d.contract.tag].image);
  const old='bb60b1f6ee5c6b8955e02e80b1dfa157ba25af164ebe75295c42ee00d6bbb006';
  const sources=['fp4_choices.py','fp4_registry.py','stream_device.py','stream_protocol.py','stream_run.py'];
  const legacy=d.sources['stream_run.py']==='58f794673abf8a30a03be6a4e77efa496ae1bfe9db0077563f2a6fba514a01a9';
  const two=d.sources['stream_run.py']==='45a973f383e9bca9026b2761355698ad1782a33d00f2f7ae292fdae6a98fbb0d';
  const four=d.sources['stream_run.py']==='ec47aa84b34c2f3c60c8bc4dd20e0b133798fd720266c62a6d760d4b7f22e80e';
  if(four)assert(d.mode==='pilot'&&hex(meta)==='796051a88cd928e7de48a4ed4c4c889fadf9550b9e1693abcbdac490187d7486');
  const three=d.sources['stream_run.py']==='5606c992adb69bb2f020ae79fa803b9ed3dfd8a4dd9d4c9a7b13ec5b727d6df0';
  if(three)assert(d.mode==='pilot'&&hex(meta)==='d109da9b26eeb670649ba962aead0ac27716afa31b62f3178d386baf416304a6');
  if(two)assert(d.mode==='pilot'&&hex(meta)==='59804845395f86f7b3bbe35bd54fb2ca2c2dbf21a285889dc9df418a0d259cd8');
  if(legacy){
    const bound={host:'61efcc2285fb68ea70953e937ccae9c3194a669b6e4daa76fb44793218149369',pilot:'597d4a56f28001593cb14a0239db48483a62eb9e051aede891ee3622e1a95d4e'};
    assert.equal(bound[d.mode],hex(meta));
  }else if(!host){
    sources.unshift('client_watch.py');
    clientEvidence(d);
    if(!two&&!three){
      sources.push('nvml_observe.py','policy_probe.py','policy_meter.py');
      require('./policy_meter.cjs').check(d);
      if(!four){sources.push('pdh_spacing.py');require('./pdh_spacing.cjs').validate(d)}
    }
    if(!two){sources.push('pdh_pair.py','precheck.py');sources.sort();counterEvidence(d)}
  }
  assert.deepEqual(Object.keys(d.sources).sort(),sources);
  for(let [name,id] of Object.entries(d.sources)){
    if(name==='stream_run.py'&&legacy)name='stream_entry_v1.txt';
    if(name==='stream_run.py'&&two)name='stream_entry_v2.txt';
    if(name==='stream_run.py'&&three)name='stream_entry_v3.txt';
    if(name==='stream_run.py'&&four)name='stream_entry_v4.txt';
    if(name==='stream_protocol.py'&&id===old){
      assert(host&&hex(meta)==='61efcc2285fb68ea70953e937ccae9c3194a669b6e4daa76fb44793218149369');
      name='host_protocol_v1.txt'
    }
    assert.equal(hex(read(__dirname,name)),id)
  }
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
    if(d.mode==='duration')assert.equal(frozen.main_manifests[e],lock.manifest);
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
  const counted=host?0n:ops*BigInt(hits);
  assert.equal(BigInt(meta.toString().match(/"logical_ops":([0-9]+)/)[1]),counted);
  assert.equal(d.score.words,4177920*hits);assert.equal(d.score.shots,hits);
  fifo(r,host?null:d);
  let bound=null;
  if(host){
    assert.equal(d.score.full_rate,null);assert.equal(d.score.event_rate,null);
  } else {
    approx(d.score.full_rate,Number(counted)/Number(elapsed)/1000);
    approx(d.score.event_rate,Number(counted)/Number(ev)/1000);
    assert.equal(d.score.rate_threshold,counted>=3352000n*elapsed);
    assert.equal(d.samples.length,d.checkpoints.filter(x=>x[1]>=0).length);
    assert.equal(d.checkpoints.length,hits+27);
    for(const x of d.samples){
      assert.equal(x.limit,400);assert.equal(x.enforced,400);assert(x.C<63&&x.compute<.5&&x.external<35&&!(x.flags&232));
    }
    assert(d.seen&&d.after_release&&d.final_check);
    assert.equal(schedule(r,d.elapsed_ns),ev);
    bound=guard(d,r);
    controls(d,hits,frozen.arms[d.contract.tag].nt,frozen.arms[d.contract.tag].reg);
    if(d.mode==='duration'){
      assert(elapsed>=minimum&&BigInt(r.at(-4)[4])>=minimum&&BigInt(r.at(-20)[4])<minimum);
      assert.deepEqual(d.score.minute_shots,mins);
    }
  }
  return {mode:d.mode,inputs:uniqueIn.size,verified_shots:hits,groups:hits/N,words:hits*4177920,elapsed_ns:d.elapsed_ns,
    device_rate:host?null:d.score.full_rate,max_gap_ns:bound,threshold:d.mode!=='duration'?null:counted>=3352000n*elapsed,
    device_pass:d.mode!=='duration'?null:counted>=3352000n*elapsed&&bound<=1e9&&d.checkpoints[19+hits][1]-d.checkpoints[18][1]>1};
}
if(require.main===module)console.log(inspect(process.argv[2],process.argv.slice(3)));
module.exports={context,frame,counterEvidence,clientEvidence,inspect,schedule,gapBound,guard,fifo,controls};
