'use strict';
// Independent replay in observation order. UTC-second buckets are only a candidate index.
const assert=require('node:assert/strict'),fs=require('node:fs'),zlib=require('node:zlib'),crypto=require('node:crypto');
const B=1000000000n, step=50000000n, r=750000000n;
const abs=x=>x<0n?-x:x;
const bytes=p=>p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p);
const A='n mono_ns finished_ns utc_ns ok uptime accepted invalid hps share_work eta_ms effort_bp fee_bp power_w temp_C util core_mhz mem_mhz ping_ms pool_online last_share_utc';
const P='index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW instant_mW usage_mW C util sm_mhz mem_mhz flags wall_delta_ns';
function csv(path,header){
  let lines=bytes(path).toString('ascii').split(/\r?\n/);
  assert.equal(lines.pop(),'','incomplete CSV');
  assert.equal(lines.shift(),header.replaceAll(' ',','));
  return lines.map(l=>l.split(','));
}
function digest(rows){
  const h=crypto.createHash('sha256');
  for(const v of rows)h.update(v.join(',')+'\n','ascii');
  return h.digest('hex');
}
function series(rows,w,m){
  let cuts=[],segments=[];
  for(let i=0;i<rows.length;i++){
    let v=rows[i],u=rows[i-1];
    assert(v.length===(m===3?16:21));
    for(let x of v.slice(0,m===3?16:5))assert(x!==null&&x>=0n);
    if(m===3)assert(v[1]<=v[2]&&v[2]<=v[3]&&v[10]<200n&&v[11]<=100n);
    else assert(v[1]<=v[2]&&(v[4]===0n||v[4]===1n));
    if(i){
      assert(v[0]>u[0]&&v[1]>u[m===3?3:2]);
      if(m===3)assert(v[4]>=u[4]);
      const dw=v[w]-u[w],dt=v[m]-u[m];
      if(dw<=0n||abs(dw-dt)>step)cuts.push(i);
    }
    segments.push(cuts.length);
  }
  return [cuts,segments];
}
function limits(data,l,h){
  const a=data[l],b=data[h],missing=Number(b[0]-a[0])-(h-l),samples=h-l+1;
  const energy_mJ=Number(b[4]-a[4]),duration_ns_x2=Number((b[1]-a[1])+(b[2]-a[2]));
  let limit_deviations=0,software_power_flag=0,other_flags_232=0,max_gap_ns=0;
  for(let j=l;j<=h;j++){
    let v=data[j];
    if(j>l)max_gap_ns=Math.max(max_gap_ns,Number(v[2]-data[j-1][1]));
    if(v[5]!==400000n||v[6]!==400000n)limit_deviations++;
    if(v[14]&4n)software_power_flag++;
    if(v[14]&232n)other_flags_232++;
  }
  return {first:Number(a[0]),last:Number(b[0]),samples,missing,energy_mJ,duration_ns_x2,limit_deviations,
    max_gap_ns,software_power_flag,other_flags_232,mean_power_W:duration_ns_x2?energy_mJ*2e6/duration_ns_x2:null};
}
function replay(api,nv,origin){
  const as=rows=>rows.map(row=>row.map(x=>x===''||x===null?null:BigInt(x)));
  const a=as(api),v=as(nv);
  assert(a.length>=2&&v.length>=2);
  const [clock_cuts,p]=series(v,15,3),[api_cuts,q]=series(a,3,1);
  const whole=limits(v,0,v.length-1);
  let utc_nonincreasing_all=0;
  const index=new Map();
  for(let j=0;j<v.length;j++){
    const b=(origin+v[j][15])/B;
    if(!index.has(b))index.set(b,[]);
    index.get(b).push(j);
    if(j&&v[j][15]<=v[j-1][15])utc_nonincreasing_all++;
  }
  const excluded={bad_request:0,no_neighbor:0,ambiguous_clock:0,tied:0,reused_or_earlier:0};
  const joins=[],starts=[];let low=Infinity,high=-1;
  for(let i=0;i<a.length;i++){
    let t=a[i][3]+(a[i][2]-a[i][1])/2n;
    const cand=[],epochs=new Set();
    for(let k=t/B-1n;k<=t/B+1n;k++){
      for(const j of index.get(k)||[]){
        const d=t-origin-v[j][15];
        if(abs(d)>r)continue;
        low=Math.min(low,j);high=Math.max(high,j);
        epochs.add(p[j]);cand.push([abs(d),j,d]);
      }
    }
    if(!a[i][4]){excluded.bad_request++;continue}
    if(!cand.length){excluded.no_neighbor++;continue}
    if(epochs.size!==1){excluded.ambiguous_clock++;continue}
    cand.sort((x,y)=>Number(x[0]-y[0]));
    const [size,j,diff]=cand[0];
    if(cand.length>1&&cand[1][0]===size){excluded.tied++;continue}
    const [ii,jj]=joins.length?joins.at(-1):[-10,-10];
    if(j<=jj){excluded.reused_or_earlier++;continue}
    if(i!==ii+1||a[i][0]!==a[ii][0]+1n||p[jj]!==p[j]||q[ii]!==q[i]||v[j][0]-v[jj][0]!==BigInt(j-jj))starts.push(joins.length);
    joins.push([i,j,diff]);
  }
  const blocks=starts.map((x,i)=>limits(v,joins[x][1],joins[(starts[i+1]??joins.length)-1][1]));
  const first=Math.max(0,low-1),last=Math.min(v.length-1,high+1);
  const candidate_envelope=high>=0?limits(v,first,last):null;
  let api_gap_bound_ns=0;
  for(let k=1;k<a.length;k++)api_gap_bound_ns=Math.max(api_gap_bound_ns,Number(a[k][2]-a[k-1][1]));
  const continuous_pairing=!!(api_gap_bound_ns<1e10&&blocks.length===1&&joins.length===a.length&&candidate_envelope&&!candidate_envelope.missing&&candidate_envelope.max_gap_ns<2e9&&p[first]===p[last]);
  const aligned_samples_at_400W=continuous_pairing&&whole.max_gap_ns<2e9&&whole.limit_deviations===0&&!whole.missing&&a[0][0]===0n&&v[0][0]===0n;
  return {version:3,api_gap_bound_ns,clock_cuts,api_cuts,excluded,utc_nonincreasing_all,whole,blocks,limit_deviations:whole.limit_deviations,
      candidate_envelope,continuous_pairing,aligned_samples_at_400W,mean_power_W:continuous_pairing?blocks[0].mean_power_W:null,
      comparisons:joins.length,unmatched:a.length-joins.length,
      links_hash:digest(joins),api_hash:digest(a),sample_hash:digest(v)};
}
function verify(report,api,nv,origin){
  const ans=replay(api,nv,origin);
  for(let [key,val] of Object.entries(ans))assert.deepEqual(report[key],val,key);
  return {paired:ans.comparisons,segments:ans.blocks.length,aligned_400W:ans.aligned_samples_at_400W,
    deviations:ans.limit_deviations,cuts:ans.clock_cuts.length};
}
function check(report,trace,power,method,meta){
  const src=bytes(method).toString('ascii');
  const fields=JSON.parse(src,(key,value,ctx)=>key==='utc_origin_ns'?BigInt(ctx.source):value);
  assert.equal(fields.step_ns,1000000000);
  assert(typeof fields.utc_origin_ns==='bigint'&&fields.utc_origin_ns>0n);
  const rows=csv(power,P),length=fields.duration,last_observed=Number(rows.at(-1)[0]);
  assert(Number.isSafeInteger(length)&&length>=last_observed&&length>0);
  assert.equal(rows[0][4],'0');
  assert.deepEqual(meta,{method_sha:crypto.createHash('sha256').update(src,'ascii').digest('hex'),
    planned_intervals:length,last_observed,full_sequence:rows[0][0]==='0'&&rows.length===length+1});
  return {...verify(report,csv(trace,A),rows,fields.utc_origin_ns),capture_closed:meta.full_sequence};
}
if(require.main===module){
  assert.equal(process.argv[2],'--fixtures');
  let n=0;
  for(const line of fs.readFileSync(0,'utf8').trim().split('\n')){
    const [report,api,nv,epoch]=JSON.parse(line);
    verify(report,api,nv,BigInt(epoch));
    const k=structuredClone(report);k.whole.limit_deviations+=1;
    assert.throws(()=>verify(k,api,nv,BigInt(epoch)));
    n++;
  }
  console.log('cross-checked',n,'synthetic joins and',n,'rejected reports');
}
module.exports={replay,check,verify};
