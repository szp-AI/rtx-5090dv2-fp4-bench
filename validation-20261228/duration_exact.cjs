'use strict';
// All sums below are exact integers. Use signed completions, never enqueues.
const fs=require('node:fs'),zlib=require('node:zlib'),assert=require('node:assert/strict'),path=require('node:path');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const {clientEvidence}=require('./stream_exact.cjs');
const minute=60000000000, billion=1000000000, work=70093866270720n;
const safe=v=>Number.isSafeInteger(v)&&v>=0;
const read=(base,file)=>fs.readFileSync(path.join(base,file));
function verify(doc,rows,run,summary){
  assert.equal(doc.mode,'duration');assert.equal(doc.complete,true);
  clientEvidence(doc);
  assert(summary.schema===1&&summary.source===run.artifact);
  assert.equal(run.n,rows.length);
  assert.equal(doc.elapsed_ns,run.elapsed_ns);
  assert.equal(summary.columns.join(' '),'launches sum_event_ns fastest_ns slowest_ns total_encode_ns total_compare_ns observations sm_mhz_sum thermal_max_C software_limit_count min_energy_mJ max_energy_mJ');
  let slices=Array.from({length:30},()=>[0,0,billion,0,0,0,0,0,0,0]);
  let tail=0,delay=0,total=0,low=billion,high=0,previous=0;
  for(const r of rows){
    const signed=r[6],ns=r[8],k=Math.floor((signed-1)/minute);
    assert(safe(ns)&&ns>0&&safe(signed)&&signed>0&&signed>=previous&&signed<=run.elapsed_ns);
    total+=ns;previous=signed;low=Math.min(low,ns);high=Math.max(high,ns);
    if(k>=30){tail++;delay+=ns;continue}
    const row=slices[k];row[0]++;row[1]+=ns;row[2]=Math.min(ns,row[2]);row[3]=Math.max(ns,row[3]);
    row[4]+=r[1]-r[0];row[5]+=r[5]-r[4]
  }
  assert.deepEqual([low,high,tail,delay,total],[summary.fastest_ns,summary.slowest_ns,summary.last_launches,
    summary.last_kernel_ns,run.aggregate_kernel_ns]);
  assert.deepEqual([...slices.map(r=>r[0]),tail],run.minutes);
  const origin=doc.origin_ns, samples=doc.samples;
  for(const x of samples){
    let j=Math.floor((x.e1_ns-origin)/minute);
    if(j<0||j>=30||x.sample_ns>origin+(j+1)*minute)continue;
    let row=slices[j];row[6]++;row[7]+=x.clock;row[8]=Math.max(row[8],x.C);row[9]+=Number(Boolean(x.flags&4));
  }
  function bracket(offset){
    const t=origin+offset;
    const prior=samples.findLast(v=>v.e1_ns<=t),after=samples.find(v=>v.e0_ns>=t);
    assert(prior&&after&&after.e1_ns-prior.e0_ns<2*billion);
    return [prior.delta_mJ,after.delta_mJ]
  }
  function diff(a,b){
    const [l,h]=bracket(a),[q,r]=bracket(b);
    assert(h<=q);
    return [q-h,r-l]
  }
  assert.deepEqual(diff(0,30*minute),summary.minute_energy_mJ);
  assert.deepEqual(diff(0,doc.elapsed_ns),summary.energy_mJ);
  for(let j=0;j<30;j++)slices[j].push(...diff(j*minute,(j+1)*minute));
  assert(slices.every(r=>r.every(safe)&&r[6]>0));
  assert.deepEqual(slices,summary.minutes);
  const records=doc.gpu_clients.records;
  assert.deepEqual(summary.client_audit,{method:doc.gpu_clients.policy,checks:samples.length,
    observed_interpreters:records.at(-1)[4],samples_with_background_interpreter:records.filter(r=>r[3]>0).length,interpreter_gpu_hits:0});
  return {minutes:slices.length,completed:rows.length,seconds:doc.elapsed_ns/billion,
      fastest_event_at_goal:work>=3352000n*BigInt(low),aggregate_at_goal:work*BigInt(rows.length)>=3352000n*BigInt(doc.elapsed_ns)}
}
if(require.main===module){
  const dir=process.argv[2], bytes=zlib.gunzipSync(read(dir,'run.json.gz')), t=zlib.gunzipSync(read(dir,'times.json.gz'));
  const run=JSON.parse(read(__dirname,'gpu_run.json')), doc=JSON.parse(bytes), profile=JSON.parse(read(__dirname,'duration_profile.json'));
  assert.equal(run.artifact,sha(bytes));assert.equal(run.times,sha(t));
  const rows=JSON.parse(t);
  console.log(verify(doc,rows,run,profile));
  const altered=structuredClone(profile);altered.minutes[13][6]++;
  assert.throws(()=>verify(doc,rows,run,altered));
}
module.exports={verify};
