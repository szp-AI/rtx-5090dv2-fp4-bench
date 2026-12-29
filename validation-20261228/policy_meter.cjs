'use strict';
// Reconstruct deltas from nested NVML query pairs. All offsets are relative.
const assert=require('node:assert/strict'),fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path');
const ok=n=>Number.isSafeInteger(n)&&n>=0;
const names=['sw_power','sw_thermal'];
function check(x){
  const meter=x.clock_events;
  assert.equal(meter.version,'clock-field-bracket/1');assert(!('unreadable' in x));
  assert.deepEqual(Object.keys(meter).sort(),['times','values','version']);
  assert.deepEqual(Object.keys(meter.values).sort(),names);
  const start=x.origin_ns,end=start+x.elapsed_ns,time=meter.times;
  assert.equal(time.length,4);
  for(const [a,b] of time)assert(ok(a)&&ok(b)&&b>=a);
  const [[a,b],[c,d],[e,f],[g,h]]=time;
  assert(b<=start&&start<=c&&d<=e&&f<=end&&end<=g&&h<=x.end_ns);
  if(x.checkpoints){
    const p=x.checkpoints,n=x.shots_saved+19;
    assert(x.samples[p[18][1]].sample_ns<=a&&d<=p[19][0]);
    assert(x.samples[p[n][1]].sample_ns<=e&&h<=p[n+1][0]);
  }
  const fields={};
  for(const name of names){
    const row=meter.values[name],{rc,types,us,ns}=row;
    assert(rc.length===4&&types.length===4&&rc.every(ok)&&types.every(v=>v===null||ok(v)));
    if(ns===undefined){
      assert.deepEqual(Object.keys(row).sort(),['rc','types']);
      fields[name]={state:'unavailable'};continue
    }
    assert.deepEqual(Object.keys(row).sort(),['ns','rc','types','us']);
    assert(rc.every(v=>v===0)&&types.every(v=>[3,4].includes(v)));
    assert(us.length===4&&ns.length===4&&us[0]===0&&ns[0]===0&&us.concat(ns).every(Number.isSafeInteger));
    let valid=true;
    for(let j=1;j<4;j++){
      valid&&=ns[j]>=ns[j-1]&&us[j]>=us[j-1];
      for(let i=0;i<j;i++){
        const diff=1000*(us[j]-us[i]);
        valid&&=time[j][0]-time[i][1]<=diff+1e6&&diff<=time[j][1]-time[i][0]+1e6;
      }
    }
    const inner=ns[2]-ns[1],span=us[2]-us[1];
    valid&&=inner<=span*1000+1e6&&ns[3]<=us[3]*1000+1e6;
    fields[name]=valid?{state:'reported',inner_ns:inner,outer_ns:ns[3],
      inner_reference_us:span,outer_reference_us:us[3]}:{state:'inconsistent'};
  }
  return {fields,extra_ns:h-a-x.elapsed_ns,omitted_ns:x.elapsed_ns-e+d}
}
if(require.main===module){
  const input=process.argv[2];
  if(input==='--fixtures'){
    const rows=JSON.parse(fs.readFileSync(0,'utf8'));
    for(const [x,y] of rows)if(y===null)assert.throws(()=>check(x));else assert.deepEqual(check(x),y);
    console.log('Counter fixtures',rows.length)
  }else{
    let raw=zlib.gunzipSync(fs.readFileSync(path.join(input,'run.json.gz'))),result=check(JSON.parse(raw));
    if(process.argv[3]){
      const report=JSON.parse(fs.readFileSync(process.argv[3]));
      assert.equal(require('node:crypto').createHash('sha256').update(raw).digest('hex'),report.source);
      assert.deepEqual(result,report.policy);
    }
    console.log(result)
  }
}
module.exports={check};

