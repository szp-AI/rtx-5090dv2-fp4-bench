'use strict';
const fs=require('node:fs'),c=require('node:crypto'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=f=>fs.readFileSync(path.resolve(__dirname,f)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r65'))?'../':'../release/';
const tags=['q0','free','level','half'],cap={q0:3,free:6,level:6,half:3},shared={q0:0,free:0,level:14336,half:29696};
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
const clocks=['event_ns','wall_ns','inside_ns'];
const tops=(n,ns)=>Number(BigInt(n)*ops)/(1000*ns);
function plan(){
 const raw=JSON.parse(read(root+'r61/host.json')),arms={};
 for(const [i,k] of ['q0','c8x64'].entries()){
   const v=raw.arms[k];arms[k]={...v,width:[16,4][i],warps:v.grid*v.nt/32};
 }
 same(arms.c8x64.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
 const r71='c2a353002cd65bdf17ee9bb1fd36e8d650a11b6d969d6898de70e2fc5279ad57';
 pin(root+'r71/SHA256SUMS',r71);
 const order=[],cases=['0123','0132','0213','0231','0312','0321'];
 for(let turn=0;turn<4;turn++)for(let j=0;j<6;j++){
    const f=(j+turn)%6,cycle=cases[f],index=f+3,block=[];
    for(let row=0;row<4;row++)for(let delta of [0,1,3,2])block.push(tags[+cycle[(turn+row+delta)%4]]);
    let on=['off','EATRW'];if(j%2)on.reverse();
    for(let mode of on)order.push({index,mode,turn,tags:block});
 }
 for(let mode of ['off','EATRW']){
    const sel=order.filter(q=>q.mode===mode);
    for(let j=0;j<4;j++)same(new Set(sel.map(q=>q.tags.slice(j*4,4*j+4).join(','))).size,24);
    for(let i=3;i<9;i++)for(let z=0;z<16;z++)same(new Set(sel.filter(q=>q.index===i).map(q=>q.tags[z])).size,4);
 }
 return {data:raw.inputs,arms,instructions:inst,ops:Number(ops),words:bytes,shared,limits:cap,order,r71,metrics,tags,
    primary:['half','level'],control:['level','free'],clocks,
    comparison:'permitted capacity, active warps and unprofiled times are separate',duration:null,
    screening:{min_TOPS:'2311.7824',min_ratio:'1.02244',wins:5,omit_one:true}};
}
function grid(conf){
 const out=[];
 for(let i=0;i<3;i++)for(let [j,t] of tags.entries())out.push({phase:i?'warm':'layout',index:i,slot:j,tag:t});
 for(let g of conf.order)for(let side=0;side<3;side++)for(let [slot,tag] of g.tags.entries()){
    const phase=side===1&&g.mode!=='off'?'profiled':'plain';
    out.push({phase,side,mode:g.mode,turn:g.turn,slot,tag,index:g.index});
 }
 same(out.length,2316);return out;
}
function evaluated(flat,pass){
 const masks={plain:q=>q.phase==='plain',profiled:q=>q.phase==='profiled',no_collection:q=>q.mode==='off',
    matched_center:q=>q.mode==='off'&&q.side===1,flanks:q=>q.mode!=='off'&&q.side!==1};
 const timing={};
 for(let [part,f] of Object.entries(masks)){
   const table={},rows=flat.filter(f);
   for(let key of clocks){
     const metrics={},compare={};
     for(let t of tags){
        const h=rows.filter(q=>q.tag===t);
        const sum=items=>rowsum(items.map(q=>q[key]));
        const axis=(label,n,offset=0)=>Array.from({length:n},(_,i)=>sum(h.filter(q=>q[label]===offset+i)));
        same(h.length,rows.length/4);
        const ns=sum(h);
        metrics[t]={ns,n:h.length,TOPS:tops(h.length,ns),inputs:axis('index',6,3),slots:axis('slot',16),turns:axis('turn',4)};
     }
     for(let [t,u] of [['level','free'],['half','level'],['half','free'],['free','q0'],['level','q0'],['half','q0']]){
        const x=metrics[t],y=metrics[u],wins=[],omit_min=[];
        for(let what of ['inputs','slots','turns']){
           const a=x[what],b=y[what];
           wins.push(a.filter((v,i)=>v<b[i]).length);
           omit_min.push(Math.min(...a.map((v,i)=>(y.ns-b[i])/(x.ns-v))));
        }
        const gate=BigInt(y.ns)*100000n>=BigInt(x.ns)*102244n&&BigInt(x.n)*ops*10n>=23117824n*BigInt(x.ns)
                    &&wins[0]>=5&&wins[2]===4&&omit_min.every(r=>r>1);
        compare[t+'_'+u]={ratio:y.ns/x.ns,wins,omit_min,gate};
     }
     table[key]={metrics,compare};
   }
   timing[part]=table;
 }
 const candidates=tags.slice(1).filter(t=>pass&&['plain','no_collection'].every(k=>clocks.every(c=>timing[k][c].compare[t+'_q0'].gate)));
 const observed={},overhead={};
 for(let tag of tags){
    let v=flat.filter(x=>x.tag===tag&&x.phase==='profiled');
    same(v.length,96);
    const [E,A,T,R,W]=folded(v.map(x=>x.counts));
    same(T,96*inst);
    const event_ns=rowsum(v.map(x=>x.event_ns)),wall_ns=rowsum(v.map(x=>x.wall_ns));
    observed[tag]={event_ns,wall_ns,n:96,event_TOPS:tops(96,event_ns),counts:{E,A,T,R,W},E_per_SM_event_us:1000*E/(170*event_ns),
      T_A:T/A,A_E:A/E,T_E:T/E,R_A:R/A,R_T:R/T,W_A:W/A,W_T:W/T,R_W:R/W};
    const costs={};
    for(let k of clocks){
       function factor(m){
          const one=flat.filter(x=>x.mode===m&&x.tag===tag);
          const h=rowsum(one.filter(x=>x.side===1).map(q=>q[k])),l=rowsum(one.filter(x=>x.side!==1).map(q=>q[k]));
          return 2*h/l;
       }
       let off=factor('off'),on=factor('EATRW');costs[k]={off,on,adjusted:on/off};
    }
    overhead[tag]=costs;
 }
 return {timing,candidates,observed,overhead};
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

function assess(b,j){
 const d=JSON.parse(z.gunzipSync(b)),q=plan(),expected=grid(q);
 same(sha(b),j.source_sha256);same(sha(JSON.stringify(norm(q))),d.plan);
 same(d.code,Object.fromEntries(['plan78.py','run78.py','paired78.py','study78.py'].map(k=>[k,sha(read(k))])));
 same(d.device_capacity,{q0:3,c8x64:6});same(d.capacity,cap);same(d.capacity,j.capacity_blocks);
 same(j.capacities_warps,{q0:12,free:48,level:48,half:24});
 same([d.complete,d.verified_inputs,d.rows.length,d.groups.length],[true,18,2316,48]);
 let until=0,excess=0;
 for(let [i,r] of d.rows.entries()){
    const x=expected[i];
    fields(r,'phase index slot tag shared submit_ns inside_ns words errors boundaries include_start begin_ns end_ns checked_ns wall_ns event_ns');
    for(let k of ['phase','index','slot','tag'])same(r[k],x[k]);
    same([r.shared,r.words,r.errors,r.boundaries],[shared[r.tag],bytes,0,true]);
    ok(until<r.include_start&&r.include_start<r.begin_ns&&r.begin_ns<=r.submit_ns&&r.submit_ns<r.end_ns&&r.end_ns<r.checked_ns);
    same(r.wall_ns,r.end_ns-r.begin_ns);same(r.inside_ns,r.end_ns-r.submit_ns);
    ok(nat(r.event_ns)&&r.event_ns>0&&r.event_ns<1200e6&&r.wall_ns<1400e6);
    if(999*r.event_ns>1e3*r.wall_ns+2e6)excess++;
    until=r.checked_ns;Object.assign(x,r);
 }
 let count=0;
 for(let [j,g] of q.order.entries()){
    const t=d.groups[j];
    if(g.mode==='off'){same(t,null);continue}
    fields(t,'metrics raw dropped passes planned event_ns manual');
    same([t.manual,t.passes,t.dropped,t.raw.length,t.event_ns.length],[true,1,0,16,16]);same(t.metrics,metrics);
    const keys=g.tags.map((tag,i)=>'x'+String(i).padStart(2,'0')+'_'+tag+'_'+g.index+'_'+i);
    same(t.planned,keys);
    for(let [slot,key] of keys.entries()){
       let hits=t.raw.filter(v=>v.name===key);same(hits.length,1);
       fields(hits[0],'name counters');
       const v=hits[0].counters;ok(v.length===5&&v.every(nat));
       ok(v[0]>=v[1]&&v[1]>0&&v[2]===inst&&v[3]>0&&v[4]>=v[3]);
       const z=expected[28+48*j+slot];
       same(z.event_ns,t.event_ns[slot]);same(z.phase,'profiled');z.counts=v;count++;
    }
 }
 same(count,384);
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['plain','profiled']);
 same(j.coverage.active,active);for(let [k,v] of Object.entries(monitor))same(j.coverage[k],v);
 same(j.dual,paired(d));const chk=d.samples.flatMap((s,i)=>(s.retry_bad?[0,1,1,0]:[0,1]).map(r=>[i,r]));
 same(chk,d.client_checks);same(chk.length/2,j.paired_client_checks);
 pin(root+'r64/power_interval.cjs','f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
 const e=require(root+'r64/power_interval.cjs').compare(d.samples,d.rows[0].include_start,d.rows.at(-1).checked_ns);
 const gap=Math.max(...d.samples.slice(13,-1).map((x,i)=>x.e1_ns-d.samples[12+i].e0_ns));
 same(gap,j.internal_gap_ns);near(e,j.electrical);
 same(excess,j.event_excess);same(j.timing_usable,!excess&&gap<=1e9&&e.consistent===true&&e.enough_coverage===true);
 same([j.range_count,j.exact_tensor_ranges,j.exact_tensor_count,j.words,j.continuous_verdict],[384,384,inst*384,bytes*2316,null]);
 near(evaluated(expected.slice(12),j.timing_usable),j.results);
 console.log('R78',count,j.words,j.timing_usable,j.results.candidates);
}
function fake(){
 const v=JSON.parse(fs.readFileSync(0)),q=plan();same(v.length,4);
 for(let i=0;i<4;i++){
    const jobs=grid(q).slice(12);
    for(let x of jobs){
       let t=31500000+x.slot*125000+x.index*4000;
       if(x.phase==='profiled')t+=300000;
       if(i===1&&x.tag==='level')t-=2500000;
       if(i===2&&x.tag==='half'&&x.phase==='profiled')t-=2500000;
       if(i===3&&x.tag==='half'&&x.index===6)t-=8000000;
       Object.assign(x,{event_ns:t,wall_ns:t+7200,inside_ns:t+2000});
       if(x.phase==='profiled')x.counts=[13900000000,13250000000,inst,39750000000,
          13250000000*cap[x.tag]*(x.tag==='q0'?4:8)];
    }
    const out=evaluated(jobs,true);near(out,v[i]);same(out.candidates,i===1?['level']:[]);
 }
 console.log('Generated timing and occupancy cases',v.length);
}
if(require.main===module){
 let args=process.argv.slice(2);
 if(args[0]==='--pipe')fake();
 else if(args[0]==='--plan')console.log(sha(JSON.stringify(norm(plan()))));
 else if(args.length===2)assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
 else if(!args.length)assess(read('capture78.json.gz'),JSON.parse(read('analysis78.json')));
 else throw Error('arguments');
}
