'use strict';
const fs=require('node:fs'),c=require('node:crypto'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=f=>fs.readFileSync(path.resolve(__dirname,f)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r65'))?'../':'../release/';
const base=['q0','c8x64'],added=['m2l','m2h','m2e','m4l','m4h','m4e'],tags=[...base,...added],nt=[64,128,256];
const bytes=4177920,ops=70093866270720n,inst=2139095040;
const same=ok.deepEqual,nat=v=>Number.isSafeInteger(v)&&v>=0,exact=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const fields=(d,q)=>same(Object.keys(d).sort(),q.split(' ').sort());
const rowsum=v=>v.reduce((s,t)=>s+t,0);
const folded=xs=>xs[0].map((_,i)=>{let a=rowsum(xs.map(q=>q[i]));ok(nat(a));return a});
const pin=(k,h)=>{const b=read(k);ok.equal(sha(b),h);return b};
const norm=v=>Array.isArray(v)?v.map(norm):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,norm(v[k])])):v;
function near(q,v){
 if(typeof q==='number'&&!Number.isSafeInteger(q)){
    ok(Number.isFinite(v)&&Math.abs(q-v)<=1e-12*Math.max(1,Math.abs(q)));return;
 }
 if(q===null||typeof q!=='object'){ok.equal(q,v);return}
 same(Object.keys(q).sort(),Object.keys(v).sort());for(let k of Object.keys(q))near(q[k],v[k]);
}
const clocks=['wall_ns','inside_ns','event_ns'];
const prior=fs.existsSync(path.resolve(__dirname,'../r83'))?'../r83/':'../eight83/';
const screen=require(prior+'check83.cjs'),m=require(root+'r91/check91.cjs'),probe=require(root+'r92/check92.cjs');
const checked=q=>sha(JSON.stringify(norm(q)));
const stages=['matched','drawn'],design='4839642bbae00123d7744b3fc135a997eff16295297b401e570a86f3ff68d834';
const spec=screen.plan();same(checked(spec),'6153bf0c76d89e55776332cd6f9533c1012fbd8c3b3b98f2178f666dd4d81fe0');
const inputs=JSON.parse(pin('hold93.json','fa7f1130c63119508d50ef5f7942ce3e07ba10b54e1e12df6804ce5edc15d68a'));
const sets=[JSON.parse(read(prior+'inputs83.json')),...stages.map(t=>inputs[t].data)];
for(let getter of [x=>x.seeds,x=>x.samples.map(s=>s.output_sha256),x=>x.samples.map(s=>s.input_sha256.join(''))])same(new Set(sets.flatMap(getter)).size,27);
function shape(t,n){return t==='q0'?[510,128]:t==='c8x64'?[1020,256]:[130560/n,n];}
function schedule(arm,width,stage,flags){
  ok(added.includes(arm)&&nt.includes(width)&&stages.includes(stage));
  const rows=screen.grid(spec).slice(0,72);
  if(stage==='matched'){
    same(flags,[]);
    for(let [i,r,rep,j,k] of m.schedules(tags.indexOf(arm),width)){
       rows.push({index:i+3,slot:72*r+24*rep+j,width,phase:stage,tag:tags[k]});
    }
  }else{
    ok(flags.length===288&&flags.every(f=>f===0||f===1));
    for(let [i,[index,,pos,pair,prefix]] of probe.plans(arm,width).entries()){
      [...prefix,pair[flags[i]]].forEach((tag,j)=>rows.push({tag,index,width,phase:stage,slot:pos+j}));
    }
  }
  same(rows.length,2664);
  return rows;
}
function score(arm,width,rows){
  const comparison={},good=new Set([3,4,5,6,7,8]);
  for(let b of base){
     const table=comparison[b]={};
     for(let k of clocks){
        table[k]=[];
        for(let index=3;index<9;index++){
           const x=rows.filter(r=>r.index===index);
           same(x.length,432);
           const scaled_by_25=[];
           for(let i=0;i<432;i+=72){
              const cost={};
              for(let a=i;a<i+72;a+=24)cost[x[a+23].tag]=25*x[a+23][k]+11*x[a+17][k]-33*x[a+22][k]-3*x[a+12][k];
              scaled_by_25.push(cost[b]-cost[arm]);
           }
           const sorted=scaled_by_25.toSorted((a,b)=>a-b);
           const limits_ns=[6,5,4].map(n=>Math.floor(rowsum(sorted.slice(0,n))/(25*n)));
           const passes=limits_ns[0]>=650000&&limits_ns[1]>0&&limits_ns[2]>0;
           if(!passes)good.delete(index);
           table[k].push({index,limits_ns,passes,scaled_by_25});
        }
     }
  }
  return {arm,width,comparison,common:Array.from(good),passes:good.size>=5};
}
function order(j){
  ok(j.timing_usable&&j.results.candidates.length>0);
  const opts=j.results.candidates.map(([arm,w])=>{
     const t=j.results.timing[w],ratios=[];
     for(let k of clocks)for(let b of base)ratios.push([BigInt(t[k].summary[b].ns),BigInt(t[k].summary[arm].ns)]);
     const [a,b]=ratios.reduce((u,v)=>u[0]*v[1]<=v[0]*u[1]?u:v);
     return {arm,w,a,b,wall:t.wall_ns.summary[arm].ns};
  });
  const q=opts.toSorted((x,y)=>Number(y.a*x.b-x.a*y.b)||x.wall-y.wall||tags.indexOf(x.arm)-tags.indexOf(y.arm)||x.w-y.w)[0];
  return [q.arm,q.w];
}
function paired(d){
 const q=d.paired_queries, again=new Map(d.rechecks.map(r=>[r[0],r]));
 ok.equal(q.length,d.samples.length+again.size);
 let last=0,index=0,first=0,second=0,max=0,min=Infinity;
 function pair(j,lo,hi,badCount){
   const r=q[index++];
   ok(Array.isArray(r)&&r.length===10&&r.every(nat));
   const [i,mask,a,b,c,e,x,y,n,bad]=r;
   ok(i===j&&bad===badCount&&bad<=n&&n>=x&&n>=y&&n<=x+y);
   ok(lo<=a&&a<=b&&b<=c&&c<=e&&e<=hi&&e-a<250e6);
   ok(mask>0&&mask===(Number(x>0)|2*Number(y>0)));
   if(mask!==3)ok.equal(last,3);
   if(!x){ok(c-b>=90e6);second++}
   if(!y)first++;
   last=mask;max=Math.max(max,e-a);min=Math.min(min,n);
 }
 for(const [j,s] of d.samples.entries()){
   if(again.has(j)){
      const [,,number,a,b]=again.get(j);
      pair(j,a.census1_ns,a.power0_ns,number);
      pair(j,a.power1_ns+88e6,b.census0_ns,0);
   }else pair(j,s.start_ns,s.e0_ns,0);
 }
 ok.equal(index,q.length);
 return {polls:index,first_only:first,second_only:second,longest_ns:max,smallest_union:min};
}

function review(buffer,j,stage,selected,start,past,fixture=false){
 const d=JSON.parse(z.gunzipSync(buffer)),q=spec;
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(j,'source_sha256 screen previous stage coverage capacity_blocks dual paired_client_checks electrical internal_gap_ns event_excess timing_usable capacities_warps results words passes confidence_from_file continuous_verdict causal_interpretation');
 same([j.source_sha256,j.stage,j.screen,j.previous],[sha(buffer),stage,start,past]);
 fields(d,'stage arm width screen previous draws verified_inputs paired_queries capacity client_checks complete code plan rows samples checkpoints rechecks seen final_check after_release end_ns device_capacity');
 same([d.stage,d.arm,d.width,d.screen,d.previous,d.plan],[stage,...selected,start,past,design]);
 same(d.code,Object.fromEntries(['inputs93.py','plan93.py','grade93.py','run93.py'].map(k=>[k,sha(read(k))])));
 same([d.complete,d.verified_inputs,d.rows.length,d.draws.length],[true,18,2664,stage==='matched'?0:288]);
 const flags=d.draws.map((v,i)=>{
    const [a,t,b]=v;
    ok(v.length===3&&v.every(nat)&&d.rows[79+i*9].checked_ns<a&&a<=b&&b<d.rows[80+i*9].include_start);
    return t;
 });
 const expected=schedule(...selected,stage,flags);
 same(d.device_capacity,d.capacity[256]);same(d.capacity,j.capacity_blocks);
 const limits={};
 for(let width of nt){
    fields(d.capacity[width],tags.join(' '));limits[width]={};
    for(const t of tags){
       let n=d.capacity[width][t],a=q.arms[t], [grid,block]=shape(t,width);
       ok(nat(n)&&170*n>=grid&&n*block<=1536&&n*block*a.reg<=65536);
       if(t==='q0')same(n,3);if(t==='c8x64')same(n,6);
       limits[width][t]=n*block/32;
    }
 }
 same(j.capacities_warps,limits);
 let until=0,excess=0;
 for(let [i,r] of d.rows.entries()){
    const x=expected[i];
    fields(r,'phase index slot tag width grid nt submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns');
    for(let k of ['phase','index','slot','tag','width'])same(r[k],x[k]);
    same([r.grid,r.nt],shape(r.tag,r.width));same([r.words,r.errors,r.boundaries],[bytes,0,true]);
    for(let k in r)if(!['tag','phase','boundaries'].includes(k))ok(nat(r[k]));
    ok(r.include_start<111e9);
    ok(until<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<=r.submit_ns&&r.submit_ns<r.end_ns&&r.end_ns<r.checked_ns);
    same(r.wall_ns,r.end_ns-r.begin_ns);same(r.inside_ns,r.end_ns-r.submit_ns);
    ok(nat(r.event_ns)&&r.event_ns>0&&r.event_ns<1200e6&&r.wall_ns<1400e6);
    if(999*r.event_ns>1e3*r.wall_ns+2e6)excess++;
    until=r.checked_ns;Object.assign(x,r);
 }
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,[stage]);
 same(j.coverage.active,active);for(let [k,v] of Object.entries(monitor))same(j.coverage[k],v);
 same(j.dual,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_client_checks);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.internal_gap_ns);near(e,j.electrical);
 same(excess,j.event_excess);same(j.timing_usable,!excess&&gap<=1e9&&e.consistent===true&&e.enough_coverage===true);
 const test=stage==='matched'?score(...selected,d.rows.slice(72)):probe.evaluate(...selected,d.rows.slice(72),flags);
 same(j.results,test);same(j.passes,test.passes&&j.timing_usable);
 same([j.continuous_verdict,j.words,j.confidence_from_file,j.causal_interpretation],[null,bytes*2664,false,false]);
}
function check(orig,priorReport,files,report){
 screen.assess(orig,priorReport);
 const best=order(priorReport),start=sha(orig);
 same(best,report.ranked_first);same(start,report.screen);
 ok(files.length<=2);same(report.stages.length,files.length);
 let prev=null,pass=true;
 files.forEach((data,i)=>{
    ok(pass);const v=report.stages[i];
    review(data,v,stages[i],best,start,prev);pass=v.passes;prev=sha(data);
 });
 same(report.eligible_long,files.length===2&&pass);same(report.new_speed_claim,false);
 console.log('R93',best,files.length,report.eligible_long);
}
function example(arm,width,stage,reason){
  const flags=stage==='matched'?[]:Array.from({length:288},(_,j)=>Number((13*j+Math.floor(j/7)+reason)%5>1));
  const rows=schedule(arm,width,stage,flags).slice(72);
  for(const r of rows){
     const i=r.index,slot=r.slot,u=slot%24;
     let delta=0;
     if(r.tag===arm){
       delta=[0,650000,i===5?0:650000,[4,6].includes(i)?0:1200000,slot<72?4900000:0,649999,800000][reason];
     }
     const ns=3e7+i*17-delta+(stage==='drawn'?0:(1+Math.floor(slot/24))*(4*u*u-2*u+1)+11417*(u%3));
     const t=reason===6&&r.tag===arm;
     r.event_ns=ns-(reason===6?1e6:0)+(t&&i===4?800000:0);
     r.wall_ns=ns+8200+(t&&i===6?800000:0);r.inside_ns=r.wall_ns-500;
  }
  const q=stage==='matched'?score(arm,width,rows):probe.evaluate(arm,width,rows,flags);
  return [arm,width,stage,reason,checked(q),q.passes];
}
function cases(){
  const v=[];
  for(let k of added)for(let w of nt)for(let stage of stages)for(let s=0;s<=6;s++)v.push(example(k,w,stage,s));
  return v;
}
if(require.main===module){
  const a=process.argv.slice(2);
  if(a.length===1&&a[0]==='--meter-test'){
     const synthetic=JSON.parse(fs.readFileSync(0,'utf8'));
     same(synthetic.length,2);
     for(const [i,[image,j]] of synthetic.entries()){
       const b=Buffer.from(image,'base64');
       review(b,j,stages[i],['m4h',64],'unit-test',i?'test':null,true);
       ok.throws(()=>review(b,j,stages[i],['m4h',64],'unit-test',i?'test':null));
       ok(j.passes);
     }
     console.log('Two generated timelines passed');
  }else if(a.length===1&&a[0]==='--pipe'){
     let out=JSON.parse(fs.readFileSync(0,'utf8'));
     const y=cases();same(out.length,y.length);for(let i=0;i<out.length;i++)same(out[i],y[i]);
     console.log('Compared',out.length,'generated cases including deletions and threshold equality');
  }else if(a.length>=3&&a.length<=5){
     const b=a.map(v=>fs.readFileSync(v));
     check(b[0],JSON.parse(b[1]),b.slice(3),JSON.parse(b[2]));
  }else if(!a.length){
     const v=cases();same(v.length,252);console.log('Generated cases',v.length,checked(v));
  }else throw Error('arguments');
}
module.exports={schedule,score,order,review,check};
