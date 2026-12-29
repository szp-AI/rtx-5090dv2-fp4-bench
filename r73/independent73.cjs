'use strict';
// Independent reconstruction of pages and chronological checks for the two independent trials.
const fs=require('node:fs'),crypto=require('node:crypto'),ok=require('node:assert/strict');
const path=require('node:path'),z=require('node:zlib');
const r=fs.existsSync(path.join(__dirname,'../r40'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
function locked(f,h){const b=read(f);ok.equal(sha(b),h);return b}
function obj(k,h){return JSON.parse(locked(k,h))}
function norm(x){return Array.isArray(x)?x.map(norm):x&&typeof x==='object'?
 Object.fromEntries(Object.keys(x).sort().map(k=>[k,norm(x[k])])):x}
const enc=x=>JSON.stringify(norm(x));
const scope=path.join(r,'r64/power_interval.cjs');
locked(scope,'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
const {compare}=require(scope);
const OPS=510n*8192n*65536n*128n*2n,WORDS=4177920;
const before='4d45cef2dec51cd5bf811e6fd7935cdfb5ac25a8dd1bb816e2fc778bce299028';
for(const ln of locked(path.join(r,'r70/SHA256SUMS'),before).toString('ascii').trimEnd().split('\n')){
 const [h,n]=ln.split('  ');ok.equal(path.basename(n),n);locked(path.join(r,'r70',n),h);
}
const sources=Object.fromEntries(['plan73.py','hold73.py','review73.py'].map(k=>[k,sha(read(k))]));
const sets=['first','second'],tags=['base','late','aa','both'];
const plan_hashes=['a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20','c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'];
const refs=['0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39','f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'];
const seed=['r40/plan.json','r66/plan0.json'].map((k,i)=>obj(path.join(r,k),plan_hashes[i]));
const fixed=read('fixed73.json'),input=JSON.parse(fixed),schedule={};
ok.equal(enc(input)+'\n',fixed.toString('ascii'));
const fixture=input.pages.map(t=>Buffer.from(t,'hex'));ok.equal(fixture.length,2);
const allLogs=[],wires=new Set(),golds=new Set();
function le(n,len=8){const x=Buffer.alloc(len);if(len===4)x.writeUInt32LE(n);else x.writeBigUInt64LE(BigInt(n));return x}
for(const [h,name] of sets.entries()){
 const orders=(h===0?tags:tags.toReversed()).map((t,k)=>['warm',h,k,t,81920,16]);
 const codes=h?['1203','0132','3021','2310']:['0132','1203','2310','3021'];
 for(const [k,q] of codes.entries())for(let x of q)orders.push(['paired',h,k,tags[Number(x)],81936+128*k,128]);
 schedule[name]=orders;
 const p=seed[h],q=fixture[h],logs=[];
 ok.equal(q.length,528*68);
 const manifest=[p.id,'NO_GPU_SYNTHETIC_HOST_ONLY',p.native_source,[p.seed,p.nonce,p.input_bytes,p.wire],
   [p.host_source,'transform-v1',p.words],[p.shots,p.period_ns,p.model_delay_ns,p.mode],
   [p.scope,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']];
 const header=[Buffer.from('CTX55/1\0'),...manifest.map(k=>Buffer.from(sha(JSON.stringify(k)),'hex')),le(86080),le(16,4)];
 const ctx=Buffer.from(sha(Buffer.concat(header)),'hex');
 for(let n=0;n<33;n++){
 const j=5120+n,b=q.subarray(1088*n,1088*(n+1));
 const bin=[Buffer.from('SHOTLIST55_SHA256/1\0'),ctx,le(j),le(16*j),le(16,4),le(16*16711680)],proof=[];
 for(let i=0;i<16;i++){
    const w=b.subarray(i*64,i*64+32),g=b.subarray(i*64+32,i*64+64);
    wires.add(w.toString('hex'));golds.add(g.toString('hex'));
    bin.push(le(16*j+i),le(12552120),w,le(16711680),g);proof.push(w,g,g);
 }
 const f=b.subarray(1024,1056),index=b.subarray(1056);
 ok.equal(sha(Buffer.concat(bin)),index.toString('hex'));proof.push(f,f,index,index);
 logs[j]=Buffer.concat(proof);ok.equal(logs[j].length,1664);
}
 allLogs.push(logs);
}
ok.equal(wires.size,1056);ok.equal(golds.size,1056);
ok.deepEqual(input.policy,{groups:schedule,prior:before,inputs:refs,plans:plan_hashes,controls:['base','aa'],
 tests:['late','both'],core:'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30',ids:[81920,82448],
 replications:2,calibration_bp:100,improvement_bp:100,wins:6,omit_one:true,indifference_bp:50,tie_breaker:'late',continuous:false});
const fields=(item,s)=>ok.deepEqual(Object.keys(item).sort(),s.split(' ').sort());
const nat=x=>Number.isSafeInteger(x)&&x>=0;
function validate(part,d,prev,host,logs){
 fields(part,'run start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows');
 const [,,,tag,start,n]=d,q=part.rows;
 ok.deepEqual(part.run,d);
 ok.deepEqual([q.length,part.units,part.words,part.errors,part.guards],[n,n,n*WORDS,0,true]);
 ok.equal(sha(Buffer.concat(logs.slice(start/16,(start+n)/16))),part.record_hash);
 const a=['start','boot','drain','close','end'].map(k=>part[k+'_ns']);
 ok(a.every(nat)&&prev<a[0]&&a[0]<a[1]&&a[1]<a[2]&&a[2]<=a[3]&&a[3]<=a[4]&&a[4]<120e9);
 const gap=t=>Math.max(999*t-2000000,0),late=tag==='both'||tag==='late';
 let up=0,calc=0,down=0;
 for(let i=0;i<n;i++){
   const v=q[i];ok.equal(v.length,14);ok(v.every(nat));
   const [p,b,c,r,z,h,m,e,u,k,vv,t,w,span]=v;
   ok((i?q[i-1][3]:a[1])<=p&&p<b&&b<=c&&c<=r&&r<=h&&h<=m&&m<=e&&e<=a[2]&&c<=z&&z<=h);
   if(i)ok(q[i-1][4]<=z&&q[i-1][6]<=h&&q[i-1][7]<=e);
   if(i>=6)ok(q[i-6][7]<=p);
   if(i>=3)ok(q[i-3][6]<=p);
   if(i+2<n)ok(q[i+2][3]<=h);
   if(!late)ok(z<=r);
   else if(i+1<n)ok(q[i+1][2]<=z&&z<=q[i+1][3]);
   else ok(r<=z&&z<=q[n-3][5]);
   if(host){ok(v.slice(8).every(x=>x===0));continue}
   ok(v.slice(8).every(x=>x<1e9)&&u>0&&vv>0&&w>0&&span>0);
   ok(Math.abs(u+k+vv+t+w-span)<=6000&&gap(span)<=1000*(h-b));
   up=Math.max(b*1000,up)+gap(u);calc=Math.max(calc,up)+gap(vv);
   down=Math.max(down,calc)+gap(w);ok(down<=h*1000);
 }
 ok(q.at(-1)[5]<a[3]);return a[4];
}
function instruments(d){
 const m=d.samples,parts=d.segments,cp=d.checkpoints;
 ok.deepEqual([d.seen,d.after_release,d.final_check],[true,true,true]);
 ok.equal(m[0].delta_mJ,0);ok(nat(d.end_ns)&&m.at(-1).sample_ns<=d.end_ns&&d.end_ns<120e9);
 ok.equal(cp.length,2166);ok(m[11].start_ns>=11900000000);
 const all=m.slice(),base='W limit enforced C util clock flags',load='external compute new_mixed';
 function obs(x,i,extra){
   fields(x,base+' '+load+' '+(extra?'census0_ns census1_ns power0_ns power1_ns':'start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad'));
   for(const [k,a] of Object.entries(x)){
     ok(Number.isFinite(a)&&a>=0);
     if(!['W','limit','enforced','compute','external'].includes(k))ok(nat(a));
   }
   ok(x.C<63&&x.W>0&&x.W<2000&&x.limit===400&&x.enforced===400&&x.util<=100&&!(x.flags&232));
   ok(x.external<35&&x.compute<.5&&x.compute<=x.external&&x.clock<1e5);
   if(i<12)ok(x.C<60&&x.W<170&&x.util<25);
 }
 const clients=[],retry=[];
 for(const [i,s] of m.entries()){
    obs(s,i,false);clients.push([i,0],[i,1]);
    if(i>0&&i<12)ok(s.start_ns-m[i-1].sample_ns>=990e6);
    if(i>=4)ok(m.slice(i-4,i+1).some(x=>x.external<15));
    if(s.retry_bad){clients.push([i,1],[i,0]);retry.push(i)}
 }
 ok.deepEqual(d.client_checks,clients);ok.deepEqual(d.rechecks.map(q=>q[0]),retry);
 for(const [j,delay,n,a,b] of d.rechecks){
    const x=m[j];ok(nat(delay)&&delay>=88e6&&delay<350e6&&n===x.retry_bad&&j>0);
    for(const v of [a,b]){
       obs(v,j,true);
       ok(v.census0_ns<=v.census1_ns&&v.census1_ns<=v.power0_ns&&v.power0_ns<=v.power1_ns);
    }
    ok(a.census0_ns===x.start_ns&&a.power1_ns+delay<=b.census0_ns&&b.census1_ns<=x.e0_ns&&
       x.e1_ns<=b.power0_ns&&b.power1_ns<=x.sample_ns);
    for(const k of base.split(' '))ok.equal(b[k],x[k]);
    for(const k of load.split(' '))ok.equal(x[k],Math.max(a[k],b[k]));
    all.push(a);
 }
 let t=0,j=0,k=0;
 function step(force,a,b){
   const [s,h]=cp[k++];ok(nat(s)&&s>=t&&s>=a);
   const due=force||s-m[j-1].start_ns>=205000000;
   ok.equal(h,due?j:-1);
   if(due){ok.equal(m[j].start_ns,s);t=m[j++].sample_ns}else t=s;
   ok(t<=b);
 }
 for(let i=0;i<12;i++)step(true,0,parts[0].start_ns);
 let prev=0;
 for(const p of parts){
    step(true,prev,p.start_ns);
    for(const [i,x] of p.rows.entries()){
       step(false,i?p.rows[i-1][3]:p.boot_ns,x[0]);
       if(i>=3)ok(t<=p.rows[i-3][5]);
    }
    step(true,p.close_ns,p.end_ns);prev=p.end_ns;
 }
 step(true,prev,d.end_ns);step(true,prev,d.end_ns);
 ok.equal(k,cp.length);ok.equal(j,m.length);
 const a=parts[4].start_ns,b=parts.at(-1).end_ns;
 const live=m.filter(x=>a<=x.start_ns&&x.sample_ns<=b);
 return {primary:j,pairs:clients.length/2,within:live.length,bit4:live.filter(s=>s.flags&4).length,
  peak_C:Math.max(...all.map(x=>x.C)),max_W:Math.max(...all.map(x=>x.W)),rechecks:retry.length,
  max_external:Math.max(...m.map(x=>x.external)),max_compute:Math.max(...m.map(x=>x.compute)),energy:compare(m,a,b)};
}
const sum=x=>x.reduce((a,b)=>a+b,0);
function verify(d,j,host=false){
 const name=sets[j];
 ok.equal(d.series,name);ok.equal(d.complete,true);ok.equal(d.negative,13);
 ok.equal(d.kind,host?'host':'device');ok.equal(d.fixed,sha(fixed));ok.deepEqual(d.sources,sources);
 fields(d,'complete kind series sources fixed negative segments'+(host?'':' samples seen final_check after_release client_checks checkpoints rechecks end_ns'));
 ok.equal(d.segments.length,host?4:20);
 let prev=0;
 for(const [k,y] of d.segments.entries())prev=validate(y,schedule[name][k],prev,host,allLogs[j]);
 if(host)return {category:'host',checked:64*WORDS};
 const meter=instruments(d);
 return {category:'device',checked:2112*WORDS,overlap:meter.energy.wall_ns,
   eligible:meter.energy.consistent===true&&meter.energy.enough_coverage===true,meter,sha_fixed:sha(fixed)};
}
function stats(v){
 const jobs=128*v.length,ns=sum(v.map(x=>x.end_ns-x.start_ns));
 const kernel=sum(v.flatMap(x=>x.rows.map(t=>t[10]))),returns=sum(v.map(x=>x.rows.at(-1)[5]-x.rows[0][5]));
 const rate=(n,dt)=>Number(BigInt(n)*OPS)/(1000*dt);
 return {jobs,ns,kernel,returns,wall_TOPS:rate(jobs,ns),event_TOPS:rate(jobs,kernel),interval_TOPS:rate(jobs-v.length,returns)};
}
function scores(batches,timing_ok){
 const totals={},time={},slice=v=>[v,v.slice(0,4),v.slice(4)],three=v=>slice(v).map(sum);
 for(const tag of tags){
   const v=batches.filter(q=>q.run[3]===tag);
   ok.equal(v.length,8);
   v.forEach((q,k)=>ok.deepEqual(q.run,['paired',k>>2,k%4,tag,81936+128*(k%4),128]));
   totals[tag]=slice(v).map(stats);time[tag]=v.map(x=>x.end_ns-x.start_ns);
 }
 const {base,aa}=time,control_ns={base,aa},bas=three(base),rep=three(aa);
 const control_ratios=bas.map((x,j)=>x/rep[j]);
 const control_ok=bas.every((x,j)=>Math.max(x,rep[j])*100<=Math.min(x,rep[j])*101);
 const joint=aa.map((x,i)=>x+base[i]),ca=three(joint);
 const performance={},minimum={},eligible=[];
 for(const name of ['late','both']){
   const times=time[name],ds=three(times).map(x=>x*2),ratios=ca.map((t,i)=>t/ds[i]);
   const leave=joint.map((x,i)=>(ca[0]-x)/(ds[0]-2*times[i]));
   const wins=times.filter((x,i)=>2*x<joint[i]).length;
   const good=wins>=6&&ca.every((t,j)=>t*100>ds[j]*101)&&leave.every(x=>x>1);
   if(good&&control_ok&&timing_ok)eligible.push(name);
   const k=ratios[1]<ratios[2]?1:2;
   minimum[name]=[BigInt(ca[k]),BigInt(ds[k])];
   performance[name]={times,ratios,leave_min:Math.min(...leave),wins,performance:good,
      faster_than_both:times.filter((x,k)=>x<Math.min(aa[k],base[k])).length};
 }
 let chosen=eligible[0]??null;
 if(eligible.length===2){
    const [a,b]=minimum.both,[c,d]=minimum.late;
    if((a*d-b*c)*200n>b*d)chosen='both';
 }
 return {timing_ok,control_ns,performance,totals,control_ratios,control_ok,eligible,chosen,
    words:4224*4177920,scored:4096,duration:null};
}
function test(paths){
 let runs={},parts=[];
 for(let i=0;i<2;i++){
    const src=paths?fs.readFileSync(paths[i]):read(sets[i]+'73.json.gz');
    const raw=z.gunzipSync(src),d=JSON.parse(raw),name=sets[i];
    const x=verify(d,i);x.sha256=sha(src);runs[name]=x;parts.push(...d.segments.slice(4));
 }
 return {runs,summary:scores(parts,Object.values(runs).every(y=>y.eligible))};
}
function same(x,y){
 if(x===y)return;
 if(typeof x==='number'&&!Number.isInteger(x))ok(Number.isFinite(y)&&Math.abs(x-y)<Math.max(1,Math.abs(x))*1e-12);
 else if(x!==null&&typeof x==='object'){
    ok.equal(Array.isArray(x),Array.isArray(y));
    ok.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());for(const k of Object.keys(x))same(x[k],y[k]);
 }else ok.equal(x,y);
}

if(require.main===module){
 const args=process.argv.slice(2);
 if(args[0]==='--binding'){
    ok.equal(args.length,3);
    for(let i=0;i<2;i++){
       const all=fs.readFileSync(args[i+1]);ok.equal(sha(all),refs[i]);
       ok.deepEqual(all.subarray(68*81920,68*82448),fixture[i]);
    }
    console.log('Bound',wires.size,golds.size,sha(fixed));
 }else if(args[0]==='--host'){
    ok.equal(args.length,3);
    for(let i=0;i<2;i++)verify(JSON.parse(z.gunzipSync(fs.readFileSync(args[i+1]))),i,true);
    console.log('CPU rehearsal only');
 }else if(args[0]==='--test'){
    const {synthetic,sets:s,summary}=JSON.parse(fs.readFileSync(0,'utf8'));
    ok.equal(synthetic,true);ok.equal(s.length,2);
    for(let j=0;j<2;j++)verify(s[j],j);
    same(scores(s.flatMap(q=>q.segments.slice(4)),true),summary);
    console.log('Simulated matched controls');
 }else{
   ok(args.length===0||args.length===3);
   const x=test(args.length?args:null),y=JSON.parse(args.length?fs.readFileSync(args[2]):read('analysis73.json'));
   same(x,y);console.log('Repeated transfer',x.summary.words,x.summary.control_ok,x.summary.chosen);
 }
}
