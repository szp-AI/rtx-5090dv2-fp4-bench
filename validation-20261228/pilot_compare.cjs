'use strict';
// Byte comparison and independent public projection. Use with stream_exact
// for full independent receipt validation, including both input manifests.
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const gunzip=require('node:zlib').gunzipSync,sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const {check}=require('./policy_meter.cjs'),{tighten}=require('./clock_consistency.cjs');
function collect(dirs){
  assert.equal(dirs.length,5);
  let receipts,images,epochs;
  const observations=[];
  for(const where of dirs){
    const bytes=k=>fs.readFileSync(path.join(where,k));
    const r=bytes('receipts.bin'),m=gunzip(bytes('run.json.gz')),rows=gunzip(bytes('times.json.gz'));
    const d=JSON.parse(m),t=JSON.parse(rows);
    assert.equal(d.mode,'pilot');assert.equal(d.shots_saved,256);assert(d.complete&&d.attempted_gpu);
    assert.equal(d.receipts_sha256,sha(r));assert.equal(d.times_sha256,sha(rows));
    if(!receipts){receipts=r;images=d.contract;epochs=d.epochs}
    assert(r.equals(receipts));assert.deepEqual(d.contract,images);assert.deepEqual(d.epochs,epochs);
    let n=0,s=0,below=0,h=0,c=0,w=0;
    for(const v of d.samples){
      if(v.sample_ns>d.origin_ns+d.elapsed_ns||v.start_ns<d.origin_ns)continue;
      assert(v.limit===400&&v.enforced===400&&v.C<63&&!(v.flags&232));
      n++;if(v.flags&4){s++;if(v.W<400)below++}
      h+=v.clock;c+=v.C;w=Math.max(w,Math.round(v.W*1000));
    }
    observations.push({artifact:sha(m),entry:d.sources['stream_run.py'],elapsed_ns:d.elapsed_ns,
      event_ns:t.reduce((a,r)=>a+r[8],0),observations:n,sw_limit:s,limited_below_400:below,
      mean_clock_numerator:h,mean_C_numerator:c,peak_mW:w,counter:d.clock_events?tighten(d,check(d)):null});
  }
  return {schema:'same-work-pilots/1',count:256,images,identical_receipts:sha(receipts),observations,qualifies:null}
}
if(require.main===module){
  const out=collect(process.argv.slice(2));
  assert.deepEqual(out,JSON.parse(fs.readFileSync(path.join(__dirname,'pilot_comparison.json'))));
  const rt=out.observations.map(v=>v.elapsed_ns);
  console.log('Pilot spread %',100*(Math.max(...rt)/Math.min(...rt)-1),'power flags',out.observations.map(v=>v.sw_limit))
}
module.exports={collect};

