'use strict';
// Pipe JSON from fp4_factors.py. Independently re-read the original bytes.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const result=JSON.parse(fs.readFileSync(0,'utf8'));
const root=path.basename(__dirname)==='r62'?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const compressed=fs.readFileSync(path.join(root,'r38/g1/wave01/waves.json.gz'));
const digest=crypto.createHash('sha256').update(compressed).digest('hex');
assert.equal(digest,'d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c');
assert.equal(result.raw_sha,digest);
const source=JSON.parse(z.gunzipSync(compressed));
assert.equal(result.device_pass,null);
const close=(x,y)=>assert(Number.isFinite(x)&&Math.abs(x-y)<1e-8);
const work=70093866270720;
const names=Object.keys(source.images);
assert.equal(names.length,17);
assert.deepEqual(Object.keys(result.arms).sort(),names.slice().sort());
const fetch=(tag,phase)=>source.rows.filter(x=>x.tag===tag&&x.phase===phase);
const batch=(tag,side,key)=>fetch(tag,'screen').find(x=>x.side===side&&x.key===key);
const index=(tag,phase,side)=>{
 const u=source.rows.filter(x=>x.phase===phase);
 const k=u.findIndex(x=>x.tag===tag&&x.side===side);
 const raw=source.ranges[phase].raw[k];
 assert.equal(raw.name.split('_')[1],tag);
 assert.equal(u[k].count,1);assert.equal(u[k].errors,0);
 assert.equal(raw.name,source.ranges[phase].planned[k]);
 return {t:u[k].wall_ns,key:u[k].key,c:raw.counters};
};
function stats(tag,side){
 const actual=index(tag,'tensor',side),other=index(tag,'occupancy',side);
 assert.equal(actual.key,other.key);
 const n=actual.c[3],cy=actual.c[1],t=actual.t;
 const layout=source.images[tag].layout;
 assert.equal(layout.omma+layout.qmma,n);
 assert.equal(layout.omma*2+layout.qmma,work/16384);
 const panel=Number(actual.key[1])?2040:510;
 return {panel,n,cy,t,ip:n/cy,ac:cy/(t*170),op:work/n,oc:work/cy,ns:n/t,
   ready:other.c[5]/other.c[1],tag,side};
}
const all=[];
for(const tag of names){
 const r=result.arms[tag],a=stats(tag,0);
 assert.equal(a.panel,r.panels);
 const ref=names[a.panel===510?0:4];assert.equal(ref,r.reference);
 const cost=a.n/(work/32768);
 close(cost,r.expansion);close(100*(cost-1),r.k64_percent);
 close(a.n/170*3352000/work,r.raw_per_SM_ns_needed);
 for(const side of [0,1]){
   const x=stats(tag,side),b=stats(ref,side);all.push(x);
   assert.equal(x.panel,b.panel);
   const v=r.comparisons[side];
   const use=(y,z)=>100*(y/z-1);
   close(v.instructions_per_active_cycle,use(x.ip,b.ip));
   close(v.active_cycles_per_SM_ns,use(x.ac,b.ac));
   close(v.instructions_per_SM_ns,use(x.ns,b.ns));
   close(v.logical_ops_per_instruction,use(x.op,b.op));
   close(v.logical_ops_per_active_cycle,use(x.oc,b.oc));
   close(v.separate_eligible_per_active_cycle,use(x.ready,b.ready));
   close(v.tops,use(b.t,x.t));
   close(1+v.tops/100,(1+v.instructions_per_active_cycle/100)*(1+v.active_cycles_per_SM_ns/100)*(1+v.logical_ops_per_instruction/100));
 }
 let time=0;
 for(const [i,x] of fetch(tag,'screen').entries()){
   const base=batch(ref,x.side,x.key);
   assert.equal(x.count,4);assert.equal(base.count,4);
   const factor=base.wall_ns/x.wall_ns;
   close(r.screen[i][0],100*(cost*factor-1));close(r.screen[i][1],100*(factor-1));
   time+=x.wall_ns;
 }
 close(r.screen_tops,work*16/time/1000);
}
for(const panel of [0,510,2040]){
 const use=all.filter(q=>!panel||q.panel===panel);
 const best=use.reduce((a,b)=>a.cy<=b.cy?a:b);
 const fastest=use.reduce((a,b)=>BigInt(a.cy)*BigInt(b.t)>=BigInt(b.cy)*BigInt(a.t)?a:b);
 const h=work/best.cy*fastest.cy/fastest.t/1000;
 const pair=[best,fastest].map(x=>[x.tag,x.side]);
 if(panel===0){
   close(h,result.combination);
   assert.deepEqual(pair,result.leaders.map(x=>[x.tag,x.side]));
   close(100*(Math.sqrt(3352/h)-1),result.each_gain_percent);
 }else{
   const r=result.by_shape.find(x=>x.panels===panel);
   close(h,r.tops);assert.equal(r.entries,use.length);assert.deepEqual(pair,r.best);
 }
}
console.log('34 matched tensor captures and 68 unprofiled batches. Exact operation counts verified.');
