'use strict';
const fs=require('node:fs'),c=require('node:crypto'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=f=>fs.readFileSync(path.resolve(__dirname,f)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r65'))?'../':'../release/';
const verification=require(root+'r105/verify105.cjs');
const base=['q0','xv32O3','c1','c31'],nominees=['tap0','tap1','tap3','tap6'],tags=base.concat(nominees);
const folds={tap0:0,tap1:1,tap3:3,tap6:6};
const first=24,draw=408,profile=984,end=1080;
const r105='be76af7c93e6e4bba76a3cd30b518bdadbaee3e691b4099ab8a06f0902937de2',r101='cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e';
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
 r95='9be5cebc8bed2d985099ba180b843df4dcd1508ce54be2d5ce22b4db48964f09';
for(const [n,v] of [[78,r78],[92,r92],[95,r95]])pin(root+'r'+n+'/SHA256SUMS',v);
const key=(b,k)=>k+'_'+b;
const hash=v=>sha(JSON.stringify(norm(v)));
for(const [k,h] of [[105,r105],[101,r101]])pin(root+'r'+k+'/SHA256SUMS',h);
const code=Object.fromEntries(['plan113.py','assess113.py','study113.py','return113.py','run113.py'].map(k=>[k,sha(read(k))]));
const r112='17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883';
pin(root+'r112/SHA256SUMS',r112);
const h=require(root+'r112/check112.cjs'),raw=h.checkInputs(h.verify()).results;
function plan(){
 const old=require(root+'r106/check106.cjs').plan();
 const vary=t=>base.includes(t)?t:'c31';
 const build=v=>Object.fromEntries(tags.map(t=>[t,v[vary(t)]]));
 const draws=[],order=[],plain=[];
 for(let i=0;i<6;i++){
    const ring=range(8).map(j=>tags[(3*i+(1+2*(i%4))*j)%8]);
    const grid=range(8).flatMap(t=>carry.seq.map(x=>ring[(x+t)%8]));
    grid.forEach((t,j)=>plain.push(['plain',i+3,j,t]));
    const first=grid.slice(0,8);
    order.push({index:i+3,mode:'EATRW',tags:first.concat(first.toReversed())});
    const trial=[];
    for(let r=0;r<24;r++)for(let j=0;j<4;j++)trial.push([4*r+j,(r+i+j*((r+i)%2?3:1))%4]);
    draws.push(trial);
 }
 return {r112,r106:hash(old),arms:old.arms,tags,keys:build(old.keys),args:build(old.args),
   outputs:old.outputs,controls:base,nominees,folds,order,draws,plain,selection:'minimum worst total, listed order',
   clocks,metrics,ops:Number(ops),instructions:inst,words:bytes,rule:{...old.rule,contrasts:12,threshold_family:120,primary_controls:4},continuous:false};
}
const spec=plan();same(hash(spec),'fde2c244e05d30f570d6a2cc2d2c82a0829d4c0ef19f743147214dfda5a7247f');
function block(rows,i){
 const pos=64*i;
 const a=rows.slice(pos,pos+64);same(a.length,64);
 for(const [j,r] of a.entries())same([r.phase,r.index,r.slot,r.tag],spec.plain[pos+j]);
 return a;
}
function select(plain){
 same(plain.length,384);
 const part=range(6).flatMap(i=>block(plain,i));
 const score=nominees.map(k=>Math.max(...clocks.map(t=>rowsum(part.filter(o=>o.tag===k).map(r=>r[t])))));
 return nominees[score.indexOf(Math.min(...score))];
}
function pairs(t){
 ok(nominees.includes(t));return base.map(b=>[b,t]);
}
function grid(selected,bits){
 same(bits.length,576);
 const groups=pairs(selected),out=[];
 for(let index=0;index<3;index++)tags.forEach((tag,slot)=>out.push({phase:index?'warm':'layout',index,slot,tag}));
 for(let [phase,index,slot,tag] of spec.plain)out.push({phase,index,slot,tag});
 for(let [i,v] of spec.draws.entries())for(let [slot,pair] of v){
    const bit=bits[96*i+slot];ok(bit===0||bit===1);
    out.push({phase:'draw',index:3+i,slot,pair,tag:groups[pair][bit]});
 }
 for(let q of spec.order)q.tags.forEach((tag,slot)=>out.push({phase:'profiled',index:q.index,slot,tag}));
 same(out.length,end);
 return out;
}
function summarize(raw){
  const hits=rowsum(raw.map(r=>r.wins));
  const t=sign.tail(144,hits),direction_ok=12000n*t<=1n<<144n;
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

function prediction(plain,probes,sound){
 const selected=select(plain),groups=pairs(selected);
 same(probes.length,576);
    const summary={},calibration=[],comparisons={};
    const targets=groups;
    const blocks=range(6).map(i=>block(plain,i)),rows=blocks.flat();
    for(let t of clocks){
       const part=summary[t]={};
       for(let tag of tags){
          let x=rows.filter(r=>r.tag===tag);same(x.length,48);
          const ns=rowsum(x.map(v=>v[t]));part[tag]={n:48,ns,tops:tops(48,ns)};
       }
    }
    for(let [b,a] of targets)comparisons[key(b,a)]=Object.fromEntries(clocks.map(t=>[t,[]]));
    for(let [i,x] of blocks.entries()){
       const palette=range(8).map(j=>x[8*j].tag),data={};
       const probe=probes.slice(96*i,96*(i+1));
       for(let t of clocks){
          const effect=carry.estimate(x.filter(v=>v.slot%8>=2).map(v=>v[t]));
          const c=data[t]={};
          for(const [j,[b,a]] of targets.entries()){
             const id=key(b,a);
             c[id]=effect(palette.indexOf(b),palette.indexOf(a));
             const threshold_16ns=rowsum(x.filter(v=>v.tag===b||v.tag===a).map(v=>v[t]));
             const item=probe.filter((v,z)=>spec.draws[i][z][1]===j);
             same(item.length,24);
             const time=[b,a].map(tag=>item.filter(o=>o.tag===tag).map(o=>o[t]));
             const ds=item.map(v=>(16*v[t]-threshold_16ns)*(v.tag===b?1:-1));
             comparisons[id][t].push({n:time.map(a=>a.length),ns:time.map(rowsum),threshold_16ns,
                 wins:ds.filter(x=>x>0).length,ties:ds.filter(x=>x===0).length});
          }
       }
       calibration.push(data);
    }
    for(let pair of Object.values(comparisons))for(let t of clocks)pair[t]=summarize(pair[t]);
    function gate(comps){
       let inputs=[3,4,5,6,7,8],fixed=true,random=true;
       for(const [b,t] of comps)for(const clk of clocks){
          const v=summary[clk],id=key(b,t),r=comparisons[id][clk];
          const x=BigInt(v[b].ns),y=BigInt(v[t].ns);
          fixed=fixed&&100000n*x>102244n*y&&480n*ops>23117824n*y;
          random=random&&r.gate;
          inputs=inputs.filter(n=>{
             const [u,h,w]=calibration[n-3][clk][id];
             return u>=650000&&h>0&&w>0&&r.paired_inputs.includes(n);
          });
       }
       return {fixed,random,inputs,pass_gate:fixed&&random&&inputs.length>=5};
    }
    const primary=gate(targets),advance=primary.pass_gate&&sound;
    const checked_48_ns=Object.fromEntries(tags.map(t=>[t,rowsum(rows.filter(r=>r.tag===t).map(v=>v.checked_ns-v.include_start))]));
    return {selected,plain:summary,calibration,comparisons,primary,checked_48_ns,advance,candidates:advance?[selected]:[]};
}
function receipt(rows){
 const out={};
 for(let phase of ['layout','warm','plain','draw','profiled']){
    let a=rows.filter(r=>r.phase===phase);
    out[phase]={results:a.length,launches:rowsum(a.map(v=>v.launches)),host_submit:rowsum(a.map(v=>v.submitted_ns-v.submit_ns)),
       checked_span:a.at(-1).checked_ns-a[0].include_start,
       by_tag:Object.fromEntries(tags.map(t=>[t,a.filter(v=>v.tag===t).length]))};
 }
  const intermediate_words=rowsum(rows.map(r=>r.index?(folds[r.tag]??0)*bytes:0));
  const prefix_and_guard_bytes=rowsum(rows.map(r=>r.copied)),copies=rowsum(rows.map(r=>r.reads));
  same(prefix_and_guard_bytes,intermediate_words*4+983040*rows.filter(r=>r.index&&nominees.includes(r.tag)).length);
  return {...out,intermediate_words,prefix_and_guard_bytes,copies,all_launches:rowsum(rows.map(r=>r.launches)),complete_jobs:1072,checked_words:end*bytes};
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
 fields(j,'validation source_sha256 coverage capacity_blocks dual paired_client_checks electrical internal_gap_ns event_excess timing_usable capacities_warps results receipt counters range_count exact_tensor_ranges exact_tensor_count words scale_checked_words continuous_verdict causal_interpretation independent_randomness_verified');
 same(j.causal_interpretation,false);
 same(sha(b),j.source_sha256);same(hash(q),d.plan);
 same(d.code,code);
 const collected=Buffer.from(d.validation,'base64');
 same(collected.toString('base64'),d.validation);
 verification.assess(collected,j.validation,fixture);
 same(JSON.parse(z.gunzipSync(collected)).device_capacity,d.proof_capacity);
 same(d.proof_capacity,d.device_capacity);
 fields(d,'validation proof_capacity verified_inputs nominated paired_queries draws client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity');
 const flags=d.draws.map((v,i)=>{
    ok(v.length===3&&v.every(nat));const [t,x,y]=v,m=draw+i;
    ok(d.rows[m-1].checked_ns<t&&t<=y&&y<d.rows[m].include_start);return x;
 });
 const selected=select(d.rows.slice(first,draw));
 same(d.nominated.length,3);same(d.nominated[1],selected);
 const [a0,,a1]=d.nominated;
 ok(nat(a0)&&nat(a1)&&d.rows[draw-1].checked_ns<a0&&a0<=a1&&a1<d.draws[0][0]);
 const expected=grid(selected,flags),caps=d.proof_capacity;
 verification.capacity(caps);
 same(caps,d.device_capacity);same(caps,j.capacity_blocks);
 const limits=Object.fromEntries(Object.keys(caps).map(k=>[k,caps[k]*q.arms[k].nt/32]));
 same(j.capacities_warps,limits);
 ok(nat(d.availability_bytes)&&d.availability_bytes>0&&d.availability_bytes<16777216);
 for(let item of [d.host_sizes,d.device_sizes]){fields(item,'EATRW');ok(nat(item.EATRW)&&item.EATRW>0);}
 same([d.complete,d.verified_inputs,d.rows.length,d.groups.length],[true,18,end,6]);
 let until=0,excess=0;
 for(let [i,r] of d.rows.entries()){
    const x=expected[i];
    fields(r,'phase index slot tag grid nt submit_ns submitted_ns launches inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns reads copied reference');
    for(let k of ['phase','index','slot','tag'])same(r[k],x[k]);
    const arm=q.arms[q.keys[r.tag]];same([r.grid,r.nt,r.launches],[arm.grid,arm.nt,r.index===0?1:q.args[r.tag].length]);same([r.words,r.errors,r.boundaries],[bytes,0,true]);
    let prefix=[0,0,null];
    if(r.index&&nominees.includes(r.tag)){
        const m=folds[r.tag],z=raw[r.index-1];
        same(z.index,r.index);same(z.rotation,(r.index+27)%30);prefix=[60+30*m,hSize(m),z.returned[m]];
    }
    same([r.reads,r.copied,r.reference],prefix);
    for(let k in r)if(!['tag','phase','boundaries','reference'].includes(k))ok(nat(r[k]));
    ok(r.include_start<111e9);
    ok(until<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<=r.submit_ns&&r.submit_ns<r.submitted_ns&&r.submitted_ns<=r.end_ns&&r.end_ns<r.checked_ns&&r.checked_ns<116e9);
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
       const z=expected[profile+16*j+slot];
       same(z.event_ns,t.event_ns[slot]);same(z.phase,'profiled');z.counts=v;count++;
    }
 }
 same(count,96);ok(d.samples.every(x=>x.W>0));
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['plain','draw','profiled']);
 const m=d.samples;
 const a=m.findLastIndex(s=>s.sample_ns<=expected[first].include_start),h=m.findIndex(s=>s.start_ns>=expected.at(-1).checked_ns);
 const br=2e6*(m[h].delta_mJ-m[a].delta_mJ)/(m[h].e1_ns+m[h].e0_ns-m[a].e0_ns-m[a].e1_ns);
 for(let [, , ,u,v] of d.rechecks)ok(u.W>0&&v.W>0);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,rechecks:d.rechecks.length,
        max_gap_ns:Math.max(...m.slice(1).map((s,i)=>s.start_ns-m[i].start_ns)),bracket:[a,h],bracket_W:br,power_certified:false};
 near(coverage,j.coverage);
 same(j.dual,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_client_checks);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[first].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.internal_gap_ns);near(e,j.electrical);
 same(excess,j.event_excess);same(j.timing_usable,!excess&&gap<=1e9&&e.consistent===true&&e.enough_coverage===true);
 same([j.range_count,j.exact_tensor_ranges,j.exact_tensor_count,j.words,j.scale_checked_words,j.continuous_verdict,j.independent_randomness_verified],
    [96,96,inst*96,bytes*end,bytes*8,null,false]);
 const observed={},diag=expected.slice(profile);
    same(diag.length,96);
    for(const tag of tags){
       const v=diag.filter(x=>x.tag===tag);
       const repeat=12;same(v.length,repeat);
       const [E,A,T,R,W]=folded(v.map(x=>x.counts));same(T,repeat*inst);
       const event_ns=rowsum(v.map(x=>x.event_ns)),wall_ns=rowsum(v.map(x=>x.wall_ns));
       observed[tag]={event_ns,wall_ns,n:repeat,event_TOPS:tops(repeat,event_ns),counts:{E,A,T,R,W},E_per_SM_event_us:1000*E/(170*event_ns),
            T_A:T/A,A_E:A/E,T_E:T/E,R_A:R/A,R_T:R/T,W_A:W/A,W_T:W/T,R_W:R/W};
    }
 near(observed,j.counters);same(receipt(d.rows),j.receipt);near(prediction(expected.slice(first,draw),expected.slice(draw,profile),j.timing_usable),j.results);
 if(!fixture)console.log('R113 checked',count,j.words,j.timing_usable,j.results.candidates);
}
function hSize(m){return 983040+16711680*m}
function saving(n,p,t,i){
 if(n===9&&t==='xv32O3')return 2000000;
 if([10,14].includes(n)&&t==='tap3')return 2100000;
 if(n===13&&t==='c1')return 1350000;
 if(n===14&&t==='c31')return 2200000;
 if(n===15&&['tap0','tap6'].includes(t))return 1800000;
 if(n===16&&t==='tap6')return 1600000;
 if(t!=='tap1')return 0;
 if(n===9)return 2000000;
 if(n===7)return 649999;
 if([1,8,11,12,13].includes(n))return n===12&&p==='draw'&&i>=7?0:1400000;
 if(n===2&&p==='draw'||n===3&&p==='plain'||n===4&&p==='profiled'||n===5&&i<7||n===6&&i<8)return 2200000;
 return 0;
}
function fake(){
 const cases=JSON.parse(fs.readFileSync(0,'utf8'));same(cases.length,17);
 for(let [n,truth] of cases.entries()){
    const flags=spec.draws.flatMap((choices,i)=>choices.map(([j,b])=>{
       const turn=Math.floor(j/4);
       if(n===8)return 0;
       if([11,12].includes(n))return Number(turn<1+(5*i+b)%23);
       return (turn+b+i)%2;
    }));
    function row(phase,index,slot,tag){
       const cost=30500000+index*37-saving(n,phase,tag,index);
       return {phase,index,slot,tag,checked_ns:cost+1108200,include_start:0,wall_ns:cost+8200,inside_ns:cost+7700,event_ns:cost};
    }
    const a=spec.plain.map(x=>row(...x));
    const b=grid(select(a),flags).slice(draw,profile).map(v=>row(v.phase,v.index,v.slot,v.tag));
    near(prediction(a,b,true),truth);
    if(n===1)same(prediction(a,b,false).candidates,[]);
 }
 console.log('R113 synthetic scenarios',cases.length);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--plan')console.log(hash(spec));
 else if(args.length===1&&args[0]==='--pipe')fake();
 else if(args.length===1&&args[0]==='--meter-test'){
    const [b,j]=JSON.parse(fs.readFileSync(0,'utf8'));
    assess(Buffer.from(b,'base64'),j,true);
    console.log('R113 in-memory fixture only. No hardware result.');
 }else if(args.length===2)assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
 else throw Error('Expected --plan, --pipe, --meter-test or trace.json.gz summary.json');
}
module.exports={assess,prediction,plan};