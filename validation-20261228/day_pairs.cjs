'use strict';
// Independent recovery of comparisons. Count each supported receipt in each applicable shift using differences.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),a=require('node:assert/strict');
const home=process.argv[2],raw=f=>fs.readFileSync(path.join(home,f)),obj=f=>JSON.parse(raw(f)),gz=f=>JSON.parse(z.gunzipSync(raw(f)));
const published=JSON.parse(fs.readFileSync(path.join(__dirname,'day_pairs.json')));
const file='after224/closed/',log=gz(file+'mining.json.gz'),plan=obj(file+'plan.json');
const end=log.parts.filter(x=>x.jobs.length),newer=end.at(-1),earlier=end.at(-2);
a.equal(newer.version,'2.24.0');a.equal(earlier.version,'2.23.0');a.equal(earlier.last,newer.first);
const unit=2**53,D=86400;
const obs=BigInt(raw('follow/meter/method.json').toString().match(/"utc_origin_ns"\s*:\s*(\d+)/)[1]);
const meter=Number((obs+999999999n)/1000000000n)+5;
const boot=earlier.first+plan.epoch-newer.first;
const shift=plan.epoch,second=plan.until-D;
const events=[];
for(const p of end){
 let left=p.reports.at(-1)[2];
 for(const [t,k] of p.outcomes){
    let s=t+shift-newer.first;
    if(k==='ok'&&--left<0){a(s>second+D||s<=meter);continue}
    if(s>meter&&s<=second+D)events.push([s,k])
 }
 a(left<=0)
}
function run(l,r){
 const count=(lo,hi)=>{
    let ok=0,stale=0,errors=0,invalid=0;
    for(const [t,k] of events)if(lo<t&&t<=hi){
       if(k==='ok')ok++;
       else if(k==='stale')stale++;
       else if(k==='invalid')invalid++;
       else {a(['closed','error'].includes(k));errors++}
    }
    return [hi-lo,ok,stale,invalid,errors]
 };
 const windows={resumed:count(l,l+D),updated:count(r,r+D),shared:count(r,l+D),head:count(l,r),tail:count(l+D,r+D)};
 const n=r-l+1,diff=new Int32Array(n+1);
 for(let [t,k]of events)if(t>l&&t<=r+D&&k==='ok'){
    diff[Math.max(0,t-D-l)]++;diff[Math.min(n,t-l)]--
 }
 const acks=[];let ok=0,passes=0;
 for(let j=0;j<n;j++){ok+=diff[j];acks.push(ok);passes+=+(ok>=3837)}
 const caps=[0,0,0];
 for(let j=l;j<r;j+=3600){
    let last=Math.min(j+3600,r),z=count(j,last+D);
    a.equal(acks[j-l],count(j,j+D)[1]);
    caps[0]=Math.max(caps[0],acks[j-l],acks[last-l]);
    caps[1]=Math.max(caps[1],z[1]);
    caps[2]=Math.max(caps[2],z[1]+z[2]);
 }
 const peak=Math.max(...acks);
 return {windows,union:count(l,r+D),delta:acks.at(-1)-acks[0],possible_starts:n,
    lowest:Math.min(...acks),highest:peak,at_peak:acks.filter(x=>x===peak).length,passes,bin_limits:caps}
}
const out={schema:'comparison-index-1',work:unit,threshold:Math.ceil(400*1e12*D/unit),pool:null,offset_difference:boot-meter,
    comparisons:[run(meter,shift),run(boot,shift),run(shift,second)]};
a.deepEqual(out,published);
a.deepEqual(out.comparisons[1].windows.resumed,[D,2654,6,0,1]);
a.deepEqual(out.comparisons[2].windows.shared,[43434,1401,9,0,4]);
console.log('Exact journal, independent shifts',out.comparisons.map(x=>[x.windows.shared[0],x.windows.shared[1],x.delta,x.highest,x.passes]));
