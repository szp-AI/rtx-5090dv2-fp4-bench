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
const metrics=['sm__cycles_elapsed','sm__cycles_active','sm__inst_executed_pipe_tensor','smsp__warps_eligible','smsp__warps_active'].map(k=>k+'.sum');
const clocks=['wall_ns','inside_ns','event_ns'];
const tops=(n,ns)=>Number(BigInt(n)*ops)/(1000*ns);
const r86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0',r87='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be';
pin(root+'r86/SHA256SUMS',r86);pin(root+'r87/SHA256SUMS',r87);
const carry=require(path.resolve(__dirname,root,'r87/score87.cjs'));
function plan(){
 const raw=JSON.parse(read(root+'r61/host.json')),arms={};
 for(const [i,k] of ['q0','c8x64'].entries()){
   const v=raw.arms[k];arms[k]={...v,width:[16,4][i],warps:v.grid*v.nt/32};
 }
 same(arms.c8x64.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
 const r78='f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498',r82='9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f';
 const input_hash='c74aa7d78d158cd4c48605ad9b024a03fc56ff66e0f0e5417b2f321b735d0739';
 const data=JSON.parse(pin('inputs83.json',input_hash));
 same(data.device_run,false);same(new Set(data.seeds).size,9);
 same(data.samples.length,9);same(new Set(data.samples.map(x=>x.output_sha256)).size,9);
 for(let i=0;i<9;i++){
    const rec=data.samples[i];
    same([rec.errors,rec.words,rec.rounds],[0,bytes,i?32768:1]);
    ok(!raw.inputs.seeds.includes(data.seeds[i])&&BigInt(data.seeds[i])>=2n**63n&&BigInt(data.seeds[i])<2n**64n);
    ok(rec.input_sha256.length===2&&[rec.output_sha256,...rec.input_sha256].every(exact));
 }
 for(let [id,h] of [[78,r78],[82,r82]]){
    const dir=root+'r'+id+'/';
    for(let line of pin(dir+'SHA256SUMS',h).toString('ascii').trimEnd().split('\n')){
       let [v,file]=line.trimEnd().split('  ');same(file,path.basename(file));pin(dir+file,v);
    }
 }
 const choice=JSON.parse(read(root+'r82/selection82.json')).arms;
 const cat=JSON.parse(read(root+'r82/catalog82.json')),routes=JSON.parse(z.gunzipSync(read(root+'r82/paths82.json.gz')));
 for(let k of added){
    const row=choice[k],u=row.query,q=row.family==='base'?cat[u.i]:routes[u.i][0];
    same([u.src,u.cubin,u.regs],[q.unit_sha256,q.cubin_sha256,q.registers]);
    arms[k]={width:8,warps:4080,reg:u.regs,grid:510,nt:256,image:u.cubin,ptx:q.ptx_sha256,source:u.src,
        case:q.case,route:row.family==='base'?null:u.route};
 }
 same(new Set(tags.map(k=>arms[k].image)).size,8);
 const order=[],perms=['012','021','102','120','201','210'];
 for(const mode of ['off','EATRW'])for(let i=0;i<6;i++)for(let rank=0;rank<3;rank++){
    const j=+perms[i][rank],a=(i+3*j)&7,s=2*((i+j)%4)+1;
    const seq=[];
    const label=k=>tags[(a+s*k)&7];
    if(mode==='off'){
       for(let offset=0;offset<8;offset++)for(let k=0;k<8;k++){
          const delta=carry.seq[k];
          seq.push(label(offset+delta));
       }
       for(let x of tags){
          same(seq.filter(v=>v===x).length,8);
          for(let y of tags)if(x!==y)ok([0,3].includes(seq.filter((v,k)=>k%8<6&&v===x&&seq[k+1]===y).length));
       }
    }else for(let p=0;p<16;p++)seq.push(label(p<8?p:15-p));
    order.push({mode,rank,index:i+3,nt:nt[j],tags:seq});
 }
 return {arms,tags,nt,r82,r78,r86,r87,sensitivity:carry.spec,input_hash,words:bytes,ops:Number(ops),instructions:inst,order,controls:base,
    primary:'plain',metrics,clocks,continuous:false,
    advance:{min_ratio:'1.02244',min_TOPS:'2311.7824',min_inputs:5,omit_one:true,axes:['index','row','column','rank']}};
}
function shape(t,n){return t==='q0'?[510,128]:t==='c8x64'?[1020,256]:[130560/n,n];}
function grid(spec){
 const out=[];
 for(let j=0;j<72;j++){
    const index=Math.floor(j/24),q=Math.floor(j/8)%3,slot=j%8;
    out.push({phase:index?'warm':'layout',index,slot,width:nt[(index+q)%3],tag:tags[(slot+q+index)%8]});
 }
 for(let g of spec.order)g.tags.forEach((tag,slot)=>out.push({width:g.nt,phase:g.mode==='off'?'plain':'profiled',
     index:g.index,slot,tag,row:slot>>3,column:slot%8,rank:g.rank}));
 same(out.length,1512);return out;
}
function evaluated(flat,pass){
 const timing={},counters={},candidates=[],raw_candidates=[],history={};
 for(const n of nt){
    const widths=flat.filter(q=>q.width===n),plain=widths.filter(q=>q.phase==='plain');
    same(plain.length,384);
    const diag=widths.filter(q=>q.phase==='profiled'),blocks={},observed={};
    same(diag.length,96);
    for(const tag of tags){
       const v=diag.filter(x=>x.tag===tag);
       same(v.length,12);
       const [E,A,T,R,W]=folded(v.map(x=>x.counts));same(T,12*inst);
       const event_ns=rowsum(v.map(x=>x.event_ns)),wall_ns=rowsum(v.map(x=>x.wall_ns));
       observed[tag]={event_ns,wall_ns,n:12,event_TOPS:tops(12,event_ns),counts:{E,A,T,R,W},E_per_SM_event_us:1000*E/(170*event_ns),
            T_A:T/A,A_E:A/E,T_E:T/E,R_A:R/A,R_T:R/T,W_A:W/A,W_T:W/T,R_W:R/W};
    }
    counters[n]=observed;
    for(const key of clocks){
       const summary={},compare={};
       const rules=[['index',6,3],['row',8,0],['column',8,0],['rank',3,0]];
       for(const tag of tags){
          const jobs=plain.filter(x=>x.tag===tag);
          same(jobs.length,48);
          const ns=rowsum(jobs.map(x=>x[key]));
          const z={ns,n:48,TOPS:tops(48,ns)};
          for(let [k,w,offset] of rules){
             const arr=Array(w).fill(0),counts=Array(w).fill(0);
             for(const q of jobs){arr[q[k]-offset]+=q[key];counts[q[k]-offset]++;}
             same(counts,Array(w).fill(48/w));same(rowsum(arr),ns);z[k]=arr;
          }
          summary[tag]=z;
       }
       for(let t of tags)for(let b of tags){
          if(!((added.includes(t)&&base.includes(b))||(t==='c8x64'&&b==='q0')||
             (t[0]==='m'&&t[1]===b[1]&&['hl','eh'].includes(t[2]+b[2]))))continue;
          const x=summary[t],y=summary[b],wins={},omit_min={};
          let all=true;
          for(let [k,w] of rules){
             wins[k]=0;omit_min[k]=Infinity;
             for(let j=0;j<w;j++){
                const left=x.ns-x[k][j],right=y.ns-y[k][j];
                if(x[k][j]<y[k][j])wins[k]++;
                if(left>=right)all=false;
                omit_min[k]=Math.min(omit_min[k],right/left);
             }
          }
          const gate=BigInt(y.ns)*100000n>=BigInt(x.ns)*102244n&&wins.index>=5&&all&&
              10000n*48n*ops>=23117824n*1000n*BigInt(x.ns);
          compare[t+'_'+b]={ratio:y.ns/x.ns,wins,omit_min,gate};
       }
       same(Object.keys(compare).length,17);
       blocks[key]={summary,compare};
    }
    timing[n]=blocks;
    history[n]=carry.check(plain);
    for(const t of added)if(pass&&clocks.every(k=>base.every(b=>blocks[k].compare[t+'_'+b].gate))){
       raw_candidates.push([t,n]);
       if(history[n].eligible.includes(t))candidates.push([t,n]);
    }
 }
 return {timing,counters,candidates,raw_candidates,history};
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
 const d=JSON.parse(z.gunzipSync(b)),q=plan(),expected=grid(q);
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(d,'verified_inputs paired_queries capacity client_checks complete code plan host_sizes device_sizes availability_bytes rows groups samples checkpoints rechecks seen final_check after_release end_ns device_capacity');
 fields(j,'coverage capacity_blocks dual paired_client_checks electrical internal_gap_ns event_excess timing_usable capacities_warps results range_count exact_tensor_ranges exact_tensor_count words continuous_verdict causal_interpretation source_sha256');
 same(j.causal_interpretation,false);
 same(sha(b),j.source_sha256);same(sha(JSON.stringify(norm(q))),d.plan);
 same(d.code,Object.fromEntries(['fresh83.py','order83.py','plan83.py','run83.py','study83.py'].map(k=>[k,sha(read(k))])));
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
 ok(nat(d.availability_bytes)&&d.availability_bytes>0&&d.availability_bytes<16777216);
 for(let item of [d.host_sizes,d.device_sizes]){fields(item,'EATRW');ok(nat(item.EATRW)&&item.EATRW>0);}
 same([d.complete,d.verified_inputs,d.rows.length,d.groups.length],[true,18,1512,18]);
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
 let count=0;
 for(let [j,g] of q.order.slice(18).entries()){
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
       const z=expected[1224+16*j+slot];
       same(z.event_ns,t.event_ns[slot]);same(z.phase,'profiled');z.counts=v;count++;
    }
 }
 same(count,288);
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['plain','profiled']);
 same(j.coverage.active,active);for(let [k,v] of Object.entries(monitor))same(j.coverage[k],v);
 same(j.dual,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_client_checks);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.internal_gap_ns);near(e,j.electrical);
 same(excess,j.event_excess);same(j.timing_usable,!excess&&gap<=1e9&&e.consistent===true&&e.enough_coverage===true);
 same([j.range_count,j.exact_tensor_ranges,j.exact_tensor_count,j.words,j.continuous_verdict],[288,288,inst*288,bytes*1512,null]);
 near(evaluated(expected.slice(72),j.timing_usable),j.results);
 console.log('R83',count,j.words,j.timing_usable,j.results.candidates);
}
function fake(){
 const x=JSON.parse(fs.readFileSync(0)),spec=plan();same(x.length,7);
 for(let c=0;c<7;c++){
    const flat=grid(spec).slice(72);
    for(let row of flat){
       const t=row.tag,w=row.width;
       let ns=31100000+12500*row.slot+4800*row.index+7*w;
       if(row.phase==='profiled'){
          ns+=300000;
          const a=13250000000;
          row.counts=[13900000000,a,inst,3*a,a*(t==='q0'?12:t==='c8x64'?48:24)];
       }
       if(c===1&&w===128&&t==='m2e')ns-=2500000;
       if(c===2&&t==='m2l'&&row.phase==='profiled')ns-=2500000;
       if(c===3&&t==='m4h'&&row.index===6)ns-=8000000;
       if(c===4&&t==='m4e'&&row.column===6)ns-=12000000;
       if(c===5&&['m2h','c8x64'].includes(t))ns-=2500000;
       const conflict=c===6&&w===64&&t==='m4l';
       if(conflict)ns-=2000000;
       Object.assign(row,{event_ns:ns,inside_ns:ns+2000,wall_ns:ns+7200+(conflict?2500000:0)});
    }
    let z=evaluated(flat,true);near(z,x[c]);same(z.candidates,c===1?[['m2e',128]]:[]);
    same(evaluated(flat,false).candidates,[]);
 }
 console.log('Independent checks of seven synthetic outcomes and the no-advance rule passed');
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args[0]==='--pipe')fake();
 else if(args[0]==='--plan')console.log(sha(JSON.stringify(norm(plan()))));
 else if(args.length===2)assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
 else if(!args.length)assess(read('capture83.json.gz'),JSON.parse(read('analysis83.json')));
 else throw Error('arguments');
}
module.exports={plan,grid,assess,evaluated};
