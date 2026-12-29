'use strict';
// Node 24+ offline replay. Monotone-time rebase with integer arithmetic.
// Clock candidates are looked up through UTC-second buckets. Energy bounds
// are swept in acquisition order without using wall time or interpolation.
const fs=require('node:fs'),zlib=require('node:zlib'),assert=require('node:assert/strict'),path=require('node:path'),crypto=require('node:crypto');
const B=1000000000n, day=86400n*B, guard=50000000n, near=750000000n,abs=v=>v<0n?-v:v;
const take=p=>p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p);
const json=p=>JSON.parse(take(p).toString('utf8'),(k,v,c)=>k==='utc_origin_ns'?BigInt(c.source):v);
function load(dir,s,incomplete=false){
  const q=json(path.join(dir,'method.json'));
  assert.equal(q.step_ns,s);
  assert.equal(q.reader_sha256,'e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143');
  if(s!==1e9)assert.equal(q.logger_sha256,'d81a62060225ffd24f1f3b5fe9cfaccfceb48d6e02061514ade2d154586ffdb6');
  const v=take(path.join(dir,'power.csv')).toString('ascii').split(/\r?\n/);
  assert.equal(v.pop(),'');
  assert.equal(v.shift(),'index,enter_ns,energy_ns,exit_ns,delta_mJ,limit_mW,enforced_mW,avg_mW,instant_mW,usage_mW,C,util,sm_mhz,mem_mhz,flags,wall_delta_ns');
  const t=v.map(r=>r.split(',').map(BigInt));
  assert.equal(t[0][0],0n);assert.equal(t[0][4],0n);
  assert(Number.isSafeInteger(q.duration)&&q.duration>0);
  if(incomplete)assert(t.at(-1)[0]<BigInt(q.duration));
  else assert.equal(t.at(-1)[0],BigInt(q.duration));
  for(const a of t){
    const skew=a[1]-a[0]*BigInt(s);
    assert(skew>=0n&&skew<2n*B);
    assert(a.slice(5,10).every(n=>n<2000000n)&&a[12]<100000n&&a[13]<100000n);
  }
  return [t,t.map(a=>a[15]+q.utc_origin_ns)];
}
function profile(data){
  let h=crypto.createHash('sha256'),breaks=0,epoch=[],skip=new Set();
  for(let i=0;i<data.length;i++){
    const v=data[i];
    h.update(v.join(',')+'\n','ascii');
    assert(v.length===16&&v.every(a=>a>=0n)&&v[1]<=v[2]&&v[2]<=v[3]&&v[10]<150n&&v[11]<=100n);
    if(i){
      const u=data[i-1];
      assert(v[0]>u[0]&&v[1]>u[3]&&v[4]>=u[4]);
      if(v[15]<=u[15]||abs(v[15]-u[15]-v[3]+u[3])>guard){
        breaks++;skip.add(i);skip.add(i-1);
      }
    }
    epoch.push(breaks);
  }
  return {hash:h.digest('hex'),breaks,epoch,skip};
}
function block(rows){
  let deviations=0,avg=0,inst=0,peak0=0,peak1=0,clocks=0,other=0,gap=0,mint=Infinity,maxt=0,mink=Infinity,maxk=0;
  const aa=rows[0],bb=rows.at(-1);
  for(let j=0;j<rows.length;j++){
    let v=rows[j];
    if(v[5]!==400000n||v[6]!==400000n)deviations++;
    if(v[7]>400000n)avg++;
    if(v[8]>400000n)inst++;
    peak0=Math.max(peak0,Number(v[7]));peak1=Math.max(peak1,Number(v[8]));
    mint=Math.min(mint,Number(v[10]));maxt=Math.max(maxt,Number(v[10]));
    mink=Math.min(mink,Number(v[12]));maxk=Math.max(maxk,Number(v[12]));
    if(v[14]&4n)clocks++;if(v[14]&232n)other++;
    if(j)gap=Math.max(gap,Number(v[2]-rows[j-1][1]));
  }
  const duration_ns_x2=Number(bb[1]-aa[1]+bb[2]-aa[2]),energy_mJ=Number(bb[4]-aa[4]);
  return {samples:rows.length,first:Number(aa[0]),last:Number(bb[0]),missing:Number(bb[0]-aa[0])+1-rows.length,
    limit_deviations:deviations,peak_average_mW:peak0,peak_instant_mW:peak1,min_C:mint,max_C:maxt,min_sm:mink,max_sm:maxk,
    max_gap_ns:gap,other_flags_232:other,software_power_flag:clocks,over400_avg:avg,over400_instant:inst,
    duration_ns_x2,energy_mJ,mean_power_W:energy_mJ*2e6/duration_ns_x2};
}
function endpoints(t,utc,q){
  const i=utc.findLastIndex(w=>w<t-guard);
  const j=utc.findIndex((w,k)=>w-(q[k][3]-q[k][1])>t+guard);
  assert(i>=0&&j>i&&utc[j]-utc[i]<4n*B&&q[j][2]-q[i][1]<4n*B);
  for(let k=i;k<j;k++)assert(utc[k]<utc[k+1]&&abs(utc[k+1]-utc[k]-(q[k+1][3]-q[k][3]))<=guard);
  return [i,j];
}
function verify(x,y,a,b,z,start,seconds=86400){
  assert(Number.isSafeInteger(seconds)&&seconds>0&&seconds<=86400);
  const u=profile(x),v=profile(y);
  assert.equal(z.version,1);
  assert.deepEqual(z.hashes,[u.hash,v.hash]);assert.deepEqual(z.whole,[block(x),block(y)]);
  const map=new Map();
  for(let i=0;i<a.length;i++){let k=a[i]/B;if(!map.has(k))map.set(k,[]);map.get(k).push(i)}
  let low=0n,high=1n<<60n,prev=-1,used=0,amb=0,col=0;
  for(let j=0;j<b.length;j++){
    if(v.skip.has(j))continue;
    let i=-1,dist=B,epoch=new Set(),tie=false;
    for(let t=b[j]/B-1n;t<=b[j]/B+1n;t++){
      for(let k of map.get(t)??[]){
        const d=abs(a[k]-b[j]);if(d>near)continue;
        epoch.add(u.epoch[k]);
        if(d===dist)tie=true;
        if(d<dist){i=k;dist=d;tie=false}
      }
    }
    if(i<0)continue;
    if(epoch.size>1||tie){amb++;continue}
    if(u.skip.has(i))continue;
    if(i===prev){col++;continue}
    if(i<prev){amb++;continue}
    prev=i;
    const shift=(b[j]-y[j][3])-(a[i]-x[i][3]);
    if(shift-guard>low)low=shift-guard;
    if(shift+guard<high)high=shift+guard;
    used++;
  }
  assert(low<=high&&used>=32);
  assert.deepEqual(z.calibration,{origin_lo_ns:Number(low),origin_hi_ns:Number(high),calibration_used:used,
    local_tolerance_ns:Number(guard),span_ns:Number(guard*2n+low-high),cuts:[u.breaks,v.breaks],ambiguous:amb,collisions:col});
  let left=0,right=0,e0=0n,e1=1n<<60n,lc=0,hc=0;
  for(let j=0;j<y.length;j++){
    while(left<x.length&&x[left][2]-y[j][1]<low)left++;
    while(right<x.length&&x[right][1]-y[j][2]<=high)right++;
    if(left){let value=x[left-1][4]-y[j][4];if(value>e0)e0=value;lc++}
    if(right<x.length){let value=x[right][4]-y[j][4];if(value<e1)e1=value;hc++}
  }
  assert(lc>=32&&hc>=32&&e0<=e1);
  assert.deepEqual(z.rebasing,{energy_offset_lo_mJ:Number(e0),energy_offset_hi_mJ:Number(e1),
       lower_constraints:lc,upper_constraints:hc,width_mJ:Number(e1-e0)});
  if(start==null){assert.equal(z.requested_anchor_ns,undefined);return}
  assert.equal(z.requested_anchor_ns,start.toString());
  const ll=endpoints(start,a,x),rr=endpoints(start+BigInt(seconds)*B,b,y),[l,h]=ll,[m,n]=rr;
  assert(x[h][2]<low+y[0][1]&&high+y[0][2]<x.at(-1)[1]&&x.at(-1)[2]<low+y[m][1]);
  assert.deepEqual(z.region,[block(x.slice(l)),block(y.slice(0,n+1))]);
  const elapsed_ns=[Number(low+y[m][1]-x[h][2]),Number(high+y[n][2]-x[l][1])];
  let energy_mJ=[Number(e0+y[m][4]-x[h][4]),Number(e1+y[n][4]-x[l][4])];
  assert.deepEqual(z.utc_window,{utc_seconds:seconds,first:ll,second:rr,elapsed_ns,energy_mJ,
    mean_W:[energy_mJ[0]*1e6/elapsed_ns[1],energy_mJ[1]*1e6/elapsed_ns[0]],board_kWh:energy_mJ.map(k=>k/3.6e9)});
  if(seconds<86400){
    assert.equal(z.all_limits_sampled_400,false);
    assert(!Object.hasOwn(z,'elapsed_day'));
    return;
  }
  assert.equal(z.all_limits_sampled_400,z.whole.every(k=>!k.missing&&!k.limit_deviations&&k.max_gap_ns<2e9));
  const r0=y.findLastIndex(k=>high+k[2]<x[h][1]+day),r1=y.findIndex(k=>low+k[1]>x[h][2]+day);
  assert(r0>=0&&r1>r0&&y[r1][2]-y[r0][1]<4n*B);
  energy_mJ=[Number(e0+y[r0][4]-x[h][4]),Number(e1+y[r1][4]-x[h][4])];
  assert.deepEqual(z.elapsed_day,{left:h,right:[r0,r1],energy_mJ,mean_W:energy_mJ.map(k=>k/86400000),board_kWh:energy_mJ.map(k=>k/3.6e9)});
}
if(require.main===module){
  const [first,last,sec,file]=process.argv.slice(2);
  let [x,a]=load(first,1e9),[y,b]=load(last,999713000),report=json(file);
  verify(x,y,a,b,report,BigInt(sec)*B);
  console.log('Verified',x.length,y.length,'readings',report.elapsed_day.mean_W,'W',report.all_limits_sampled_400);
}
module.exports={verify,load};
