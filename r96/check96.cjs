'use strict';
const fs=require('node:fs'),c=require('node:crypto'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=f=>fs.readFileSync(path.resolve(__dirname,f)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r65'))?'../':'../release/';
const base=['q0','xv32O3'],added=['a60','a61','a64','a69','c61','c69'],tags=[...base,...added];
const pairs=[...added.flatMap(t=>base.map(c=>[c,t])),['c61','a61'],['c69','a69']];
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
const metrics=['sm__cycles_elapsed','sm__cycles_active','sm__inst_executed_pipe_tensor','smsp__warps_eligible','smsp__warps_active'].map(k=>k+'.sum');
const clocks=['wall_ns','inside_ns','event_ns'];
const tops=(n,ns)=>Number(BigInt(n)*ops)/(1000*ns);
const r86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0',r87='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be';
pin(root+'r86/SHA256SUMS',r86);pin(root+'r87/SHA256SUMS',r87);
const carry=require(path.resolve(__dirname,root,'r87/score87.cjs'));
const sign=require(root+'r92/check92.cjs'),range=n=>Array.from({length:n},(_,i)=>i);
const r78='f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498',r92='9a557026d1193cf7ec933f85ccaa24033902a0dab6272f488cc5b4de3d4503c1',
 r95='9be5cebc8bed2d985099ba180b843df4dcd1508ce54be2d5ce22b4db48964f09',layout='d6ce1ccd297b51d190583b603eb4e0740b375890fb5294a2744c5dd7a63639c6';
for(const [n,v] of [[78,r78],[92,r92],[95,r95]])pin(root+'r'+n+'/SHA256SUMS',v);
const key=(b,k)=>k+'_'+b;
const hash=v=>sha(JSON.stringify(norm(v)));
function plan(){
  const q=JSON.parse(read(root+'r61/host.json')).arms.q0,x=JSON.parse(read(root+'r63/targets24.json')).arms.xv32O3;
  const arms={q0:{...q,width:16,warps:2040},xv32O3:{...x,width:24,warps:1360}};
  const choices=JSON.parse(read(root+'r95/selection95.json')).choices;
  for(let k of added){
     const t=choices[k];
     arms[k]={nt:256,grid:170,blocks:1,reg:t.registers,case:t.case,image:t.image,ptx:t.ptx,source:t.source,width:24,warps:1360};
  }
  const files=JSON.parse(read(root+'r95/inputs95.json'));
  const outputs=files.data.samples.map(s=>s.output_sha256);
  outputs[0]=JSON.parse(pin('probe96.json',layout)).case.output;same(new Set(outputs).size,9);
  const plain=[],draws=[],order=[];
  for(let i=0;i<6;i++){
     const t=range(8).map(j=>tags[(3*i+(1+2*(i%4))*j)%8]);
     plain.push(range(8).flatMap(k=>carry.seq.map(v=>t[(v+k)%8])));
     const list=[];
     for(let j=0;j<336;j++){
       const turns=Math.floor(j/14),s=[1,3,5,9,11,13][(turns+2*i)%6];
       list.push([j,(i+5*turns+j%14*s)%14]);
     }
     draws.push(list);
     const ring=plain[i].slice(0,8);
     order.push({mode:'EATRW',index:3+i,tags:ring.concat(ring.toReversed())});
  }
  return {r78,r87,r92,r95,layout,arms,tags,outputs,controls:base,pairs,order,draws,plain,clocks,metrics,ops:Number(ops),
     instructions:inst,words:bytes,rule:{threshold:95,per_test:144,contrasts:42,common:5,ns:650000,ratio:'1.02244',
          tops:'2311.7824',remove_in_calibration:2,random_omit:0,one_attempt:true},continuous:false};
}
const spec=plan();
same(hash(spec),'f8c79b6175b61a86a2136433ad7260c9a1da27417b88d325011e1e3df6889ba9');
function grid(bits){
 const out=[];same(bits.length,2016);
 for(let index=0;index<3;index++)tags.forEach((tag,slot)=>out.push({phase:index?'warm':'layout',slot,index,tag}));
 for(let i of range(6)){
   const index=3+i;
   spec.plain[i].forEach((tag,slot)=>out.push({phase:'plain',slot,index,tag}));
   for(let [slot,n] of spec.draws[i]){
      const flag=bits[336*i+slot];ok(flag===0||flag===1);
      out.push({phase:'draw',slot,index,tag:pairs[n][flag],pair:n});
   }
 }
 for(let q of spec.order)q.tags.forEach((tag,slot)=>out.push({phase:'profiled',index:q.index,slot,tag}));
 same(out.length,2520);return out;
}
function summarize(raw){
  const hits=rowsum(raw.map(r=>r.wins));
  const t=sign.tail(144,hits),direction_ok=10800n*t<=1n<<144n;
  const result={raw,hits,upper_numerator:String(t),direction_ok,paired_inputs:[],speed_ratio:null,matched_TOPS:null,gate:false};
  if(raw.some(q=>q.n.includes(0)))return result;
  const denominator=5354228880n;
  const weighted=[0,1].map(i=>raw.reduce((m,r)=>m+BigInt(r.ns[i])*(denominator/BigInt(r.n[i])),0n));
  const [a,b]=weighted;
  const good=range(6).filter(i=>{
     const {ns:[x,y],n:[u,v]}=raw[i];return x*v-y*u>=650000*u*v;
  }).map(i=>i+3);
  return {...result,paired_inputs:good,speed_ratio:Number(a)/Number(b),matched_TOPS:weighted.map(w=>Number(6n*ops*denominator)/Number(1000n*w)),
      gate:direction_ok&&100000n*a>102244n*b&&60n*ops*denominator>23117824n*b&&good.length>=5};
}
function evaluate(series,sound){
  same(series.length,2400);
  const plain={},calibration=[],comparisons={},evidence={},candidates=[];
  for(let t of clocks){
    const table=plain[t]={};
    for(let k of tags){
      const u=series.filter(x=>x.phase==='plain'&&x.tag===k);
      same(u.length,48);const ns=rowsum(u.map(q=>q[t]));
      table[k]={n:u.length,ns,tops:tops(u.length,ns)};
    }
  }
  for(const [b,k] of pairs)comparisons[key(b,k)]=Object.fromEntries(clocks.map(t=>[t,[]]));
  for(let i of range(6)){
    const fixed=series.slice(400*i,400*i+64),probes=series.slice(400*i+64,400*(i+1));
    const palette=range(8).map(j=>fixed[8*j].tag),data={};
    for(let t of clocks){
      const effect=carry.estimate(fixed.filter(q=>q.slot%8>=2).map(q=>q[t]));
      const c=data[t]={};
      for(let [j,[b,k]] of pairs.entries()){
        const n=key(b,k);c[n]=effect(palette.indexOf(b),palette.indexOf(k));
        const threshold_16ns=rowsum(fixed.filter(q=>q.tag===k||q.tag===b).map(q=>q[t]));
        const block=probes.filter(q=>q.pair===j);same(block.length,24);
        const times=[b,k].map(arm=>block.filter(q=>q.tag===arm).map(r=>r[t]));
        const diffs=block.map(q=>(16*q[t]-threshold_16ns)*(q.tag===b?1:-1));
        comparisons[n][t].push({n:times.map(x=>x.length),ns:times.map(rowsum),threshold_16ns,
             wins:diffs.filter(v=>v>0).length,ties:diffs.filter(v=>v===0).length});
      }
    }
    calibration.push(data);
  }
  for(let comp of Object.values(comparisons))for(let t of clocks)comp[t]=summarize(comp[t]);
  for(let k of added){
    let common=[3,4,5,6,7,8],fixed=true,random=true;
    for(let b of base)for(let t of clocks){
       const n=key(b,k),d=comparisons[n][t];
       const x=BigInt(plain[t][b].ns),y=BigInt(plain[t][k].ns);
       fixed=fixed&&100000n*x>102244n*y&&480n*ops>23117824n*y;
       random=random&&d.gate;
       common=common.filter(q=>{
          const [delta,v,w]=calibration[q-3][t][n];
          return delta>=650000&&v>0&&w>0&&d.paired_inputs.includes(q);
       });
    }
    const advance=sound&&fixed&&random&&common.length>=5;
    evidence[k]={common,fixed,random,advance};if(advance)candidates.push(k);
  }
  return {calibration,plain,comparisons,candidates,evidence};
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

function assess(b,j,fixture=false){
 const d=JSON.parse(z.gunzipSync(b)),q=spec;
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(j,'source_sha256 coverage capacity_blocks dual paired_client_checks electrical internal_gap_ns event_excess timing_usable capacities_warps results counters range_count exact_tensor_ranges exact_tensor_count words scale_checked_words continuous_verdict causal_interpretation independent_randomness_verified');
 same(j.causal_interpretation,false);
 same(sha(b),j.source_sha256);same(hash(q),d.plan);
 same(d.code,Object.fromEntries(['probe96.py','plan96.py','effects96.py','run96.py','study96.py'].map(k=>[k,sha(read(k))])));
 fields(d,'verified_inputs paired_queries draws client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity');
 const flags=d.draws.map((v,i)=>{
    ok(v.length===3&&v.every(nat));const [t,x,y]=v,m=88+Math.floor(i/336)*400+i%336;
    ok(d.rows[m-1].checked_ns<t&&t<=y&&y<d.rows[m].include_start);return x;
 });
 const expected=grid(flags),caps=Object.fromEntries(tags.map(k=>[k,q.arms[k].blocks]));
 same(caps,d.device_capacity);same(caps,j.capacity_blocks);
 const limits=Object.fromEntries(tags.map(k=>[k,caps[k]*q.arms[k].nt/32]));
 same(j.capacities_warps,limits);
 ok(nat(d.availability_bytes)&&d.availability_bytes>0&&d.availability_bytes<16777216);
 for(let item of [d.host_sizes,d.device_sizes]){fields(item,'EATRW');ok(nat(item.EATRW)&&item.EATRW>0);}
 same([d.complete,d.verified_inputs,d.rows.length,d.groups.length],[true,18,2520,6]);
 let until=0,excess=0;
 for(let [i,r] of d.rows.entries()){
    const x=expected[i];
    fields(r,'phase index slot tag grid nt submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns');
    for(let k of ['phase','index','slot','tag'])same(r[k],x[k]);
    same([r.grid,r.nt],[q.arms[r.tag].grid,q.arms[r.tag].nt]);same([r.words,r.errors,r.boundaries],[bytes,0,true]);
    for(let k in r)if(!['tag','phase','boundaries'].includes(k))ok(nat(r[k]));
    ok(r.include_start<111e9);
    ok(until<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<=r.submit_ns&&r.submit_ns<r.end_ns&&r.end_ns<r.checked_ns);
    same(r.wall_ns,r.end_ns-r.begin_ns);same(r.inside_ns,r.end_ns-r.submit_ns);
    ok(nat(r.event_ns)&&r.event_ns>0&&r.event_ns<1200e6&&r.wall_ns<1400e6);
    if(999*r.event_ns>1e3*r.wall_ns+2e6)excess++;
    until=r.checked_ns;Object.assign(x,r);
 }
 let count=0;
 for(let [j,g] of q.order.entries()){
    const t=d.groups[j];
    same(g.mode,'EATRW');
    fields(t,'metrics raw dropped passes planned event_ns manual');
    same([t.manual,t.passes,t.dropped,t.raw.length,t.event_ns.length],[true,1,0,16,16]);same(t.metrics,metrics);
    const keys=g.tags.map((tag,i)=>'x'+String(i).padStart(2,'0')+'_'+tag+'_'+g.index+'_'+i);
    same(t.planned,keys);
    for(let [slot,key] of keys.entries()){
       let hits=t.raw.filter(v=>v.name===key);same(hits.length,1);
       fields(hits[0],'name counters');
       const v=hits[0].counters;ok(v.length===5&&v.every(nat));
       ok(v[0]>=v[1]&&v[1]>0&&v[2]===inst&&v[3]>0&&v[4]>=v[3]);
       const z=expected[2424+16*j+slot];
       same(z.event_ns,t.event_ns[slot]);same(z.phase,'profiled');z.counts=v;count++;
    }
 }
 same(count,96);
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['plain','draw','profiled']);
 const m=d.samples;
 const a=m.findLastIndex(s=>s.sample_ns<=expected[24].include_start),h=m.findIndex(s=>s.start_ns>=expected.at(-1).checked_ns);
 const br=2e6*(m[h].delta_mJ-m[a].delta_mJ)/(m[h].e1_ns+m[h].e0_ns-m[a].e0_ns-m[a].e1_ns);
 for(let [, , ,u,v] of d.rechecks)ok(u.W>0&&v.W>0);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,rechecks:d.rechecks.length,
        max_gap_ns:Math.max(...m.slice(1).map((s,i)=>s.start_ns-m[i].start_ns)),bracket:[a,h],bracket_W:br,power_certified:false};
 near(coverage,j.coverage);
 same(j.dual,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_client_checks);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.internal_gap_ns);near(e,j.electrical);
 same(excess,j.event_excess);same(j.timing_usable,!excess&&gap<=1e9&&e.consistent===true&&e.enough_coverage===true);
 same([j.range_count,j.exact_tensor_ranges,j.exact_tensor_count,j.words,j.scale_checked_words,j.continuous_verdict,j.independent_randomness_verified],
    [96,96,inst*96,bytes*2520,bytes*8,null,false]);
 const observed={},diag=expected.slice(2424);
    same(diag.length,96);
    for(const tag of tags){
       const v=diag.filter(x=>x.tag===tag);
       same(v.length,12);
       const [E,A,T,R,W]=folded(v.map(x=>x.counts));same(T,12*inst);
       const event_ns=rowsum(v.map(x=>x.event_ns)),wall_ns=rowsum(v.map(x=>x.wall_ns));
       observed[tag]={event_ns,wall_ns,n:12,event_TOPS:tops(12,event_ns),counts:{E,A,T,R,W},E_per_SM_event_us:1000*E/(170*event_ns),
            T_A:T/A,A_E:A/E,T_E:T/E,R_A:R/A,R_T:R/T,W_A:W/A,W_T:W/T,R_W:R/W};
    }
 near(observed,j.counters);near(evaluate(expected.slice(24,2424),j.timing_usable),j.results);
 if(!fixture)console.log('R96 checked',count,j.words,j.timing_usable,j.results.candidates);
}
function fake(){
 const cases=JSON.parse(fs.readFileSync(0,'utf8'));same(cases.length,13);
 for(let c=0;c<13;c++){
    const bits=[];for(let i of range(6))for(let [slot,x] of spec.draws[i])bits.push(c>=11?Number(Math.floor(slot/14)<1+(5*i+x)%23):c===8?0:(Math.floor(slot/14)+x+i)%2);
    const flat=grid(bits).slice(24,2424);
    for(let r of flat){
       const {tag,phase,index:i}=r;
       let delta=tag==='a61'?(([1,8,11,12].includes(c))?1400000:
             ((c===2&&phase==='draw')||(c===3&&phase==='plain')||(c===6&&i<8))?2200000:
             ((c===4&&phase==='profiled')||(c===5&&i<7))?3200000:
             c===7?649999:c===9?2000000:0):
             c===9&&tag==='xv32O3'?2000000:c===10&&tag==='a64'?1800000:0;
       if(c===12&&phase==='draw'&&i>=7&&tag==='a61')delta=0;
       const cost=30500000-delta+i*37;
       Object.assign(r,{event_ns:cost,wall_ns:cost+8200,inside_ns:cost+7700});
    }
    near(evaluate(flat,true),cases[c]);
    if(c===1)same(evaluate(flat,false).candidates,[]);
 }
 console.log('R96 synthetic scenarios',cases.length);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--plan')console.log(hash(spec));
 else if(args.length===1&&args[0]==='--pipe')fake();
 else if(args.length===1&&args[0]==='--meter-test'){
    const [b,j]=JSON.parse(fs.readFileSync(0,'utf8'));
    assess(Buffer.from(b,'base64'),j,true);
    console.log('R96 in-memory fixture only. No hardware result.');
 }else if(args.length===2)assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
 else throw Error('Expected --plan, --pipe, --meter-test or trace.json.gz summary.json');
}
module.exports={assess,evaluate,plan};
