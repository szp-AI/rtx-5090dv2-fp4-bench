'use strict';
// Independent reconstruction of pages and chronological checks for the duration and pilot trials.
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
const sources=Object.fromEntries(['plan74.py','run74.py','review74.py','paired74.py'].map(k=>[k,sha(read(k))]));
const plan_hashes=['a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20','c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'];
const refs=['0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39','f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'];
const seed=['r40/plan.json','r66/plan0.json'].map((k,i)=>obj(path.join(r,k),plan_hashes[i]));
const selection=JSON.parse(read('decision74.json'));
ok.equal(selection.index,'bd6e6943cbd4bb585f2ddef985bc083d509a264048595268bd7aca7b29667e74');
for(const ln of locked(path.join(r,'r73/SHA256SUMS'),selection.index).toString('ascii').trimEnd().split('\n')){
 const [h,n]=ln.split('  ');ok.equal(path.basename(n),n);locked(path.join(r,'r73',n),h);
}
const prior=obj(path.join(r,'r73/analysis73.json'),selection.analysis).summary;
ok.equal(prior.chosen,selection.candidate);ok.equal(prior.timing_ok&&prior.control_ok,true);
ok.equal(selection.source,'r73');ok.equal(selection.candidate,'late');
const periods={rehearsal:[[0,1920,1952],[1,57920,57952]],pilot:[[0,2048,3072],[1,58000,59024]],
    duration:[[0,4096,81920],[1,60000,81920]]};
const plan={scope:'fully checked, including worker start and close',choice:selection,slots:6,outstanding:3,
    words:WORDS,ops:Number(OPS),group:16,reference:refs,sources,periods,seconds:1800,target_TOPS:3352,
    kernel:'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30',r70:before,
    min_jobs_exact:86079,min_grouped_exact:86080,stop:'first group boundary at or beyond duration',
    monitoring:'relative times, paired queries, independent guard and event checks',max_gap_ns:1e9,
    windows_ms:[1000,10000,60000,300000,900000,1800000],overshoot_ceiling_ns:3e9};
function required(x){return Number((BigInt(x)*3352000n+OPS-1n)/OPS)}
ok.equal(required(1800e9),plan.min_jobs_exact);ok.equal(Math.ceil(required(1800e9)/16)*16,plan.min_grouped_exact);
function le(n,len=8){const x=Buffer.alloc(len);if(len===4)x.writeUInt32LE(n);else x.writeBigUInt64LE(BigInt(n));return x}
function rebuild(sources,mode){
 const logs=[],wires=new Set(),golds=new Set();
 for(const [h,l,u] of periods[mode]){
 const p=seed[h],q=sources[h];
 ok.equal(q.length,86080*68);ok.equal(sha(q),refs[h]);
 const manifest=[p.id,'NO_GPU_SYNTHETIC_HOST_ONLY',p.native_source,[p.seed,p.nonce,p.input_bytes,p.wire],
   [p.host_source,'transform-v1',p.words],[p.shots,p.period_ns,p.model_delay_ns,p.mode],
   [p.scope,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']];
 const header=[Buffer.from('CTX55/1\0'),...manifest.map(k=>Buffer.from(sha(JSON.stringify(k)),'hex')),le(86080),le(16,4)];
 const ctx=Buffer.from(sha(Buffer.concat(header)),'hex');
 for(let j=l/16;j<u/16;j++){
 const b=q.subarray(1088*j,1088*(j+1));
 const bin=[Buffer.from('SHOTLIST55_SHA256/1\0'),ctx,le(j),le(16*j),le(16,4),le(16*16711680)],proof=[];
 for(let i=0;i<16;i++){
    const w=b.subarray(i*64,i*64+32),g=b.subarray(i*64+32,i*64+64);
    wires.add(w.toString('hex'));golds.add(g.toString('hex'));
    bin.push(le(16*j+i),le(12552120),w,le(16711680),g);proof.push(w,g,g);
 }
 const f=b.subarray(1024,1056),index=b.subarray(1056);
 ok.equal(sha(Buffer.concat(bin)),index.toString('hex'));proof.push(f,f,index,index);
 logs.push(Buffer.concat(proof));ok.equal(logs.at(-1).length,1664);
}

 }
 const size={rehearsal:64,pilot:2048,duration:99744}[mode];
 ok.equal(wires.size,size);ok.equal(golds.size,size);ok.equal(logs.length*16,size);
 return logs;
}
const fields=(item,s)=>ok.deepEqual(Object.keys(item).sort(),s.split(' ').sort());
const nat=x=>Number.isSafeInteger(x)&&x>=0;

function validate(part,host,mode,logs){
 fields(part,'start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows decisions page_hashes');
 const tag='late',q=part.rows,n=q.length,prev=0;ok(n>0&&n%16===0);
 ok.equal(part.units,n);ok.equal(part.words,n*WORDS);ok.equal(part.errors,0);ok.equal(part.guards,true);
 if(logs){
   ok(n<=logs.length*16);
   const used=logs.slice(0,n/16);
   ok.equal(sha(Buffer.concat(used)),part.record_hash);
   ok.deepEqual(part.page_hashes,used.map(sha));
 }
 ok.equal(part.page_hashes.length,n/16);ok.equal(part.decisions.length,n/16+1);
 for(let [i,t] of part.decisions.entries()){
   ok(nat(t));ok((i?q[i*16-1][3]:part.boot_ns)<=t&&t<=(i*16<n?q[i*16][0]:q.at(-1)[4]));
 }
 const dt=part.end_ns-part.start_ns;
 if(mode==='duration'){
    ok(n<=99744&&dt>=1800e9&&dt<1803e9);
    ok(part.decisions.at(-2)-part.start_ns<1800e9&&part.decisions.at(-1)-part.start_ns>=1800e9);
 }else{ok(dt<90e9);ok.equal(n,host?64:2048);}
 const a=['start','boot','drain','close','end'].map(k=>part[k+'_ns']);
 ok(a.every(nat)&&prev<a[0]&&a[0]<a[1]&&a[1]<a[2]&&a[2]<=a[3]&&a[3]<=a[4]&&a[4]<1840e9);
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
function instruments(d){
 const m=d.samples,parts=[d.segment],cp=d.checkpoints;
 ok.deepEqual([d.seen,d.after_release,d.final_check],[true,true,true]);
 ok.equal(m[0].delta_mJ,0);ok(nat(d.end_ns)&&m.at(-1).sample_ns<=d.end_ns&&d.end_ns<1845e9);
 ok.equal(cp.length,16+d.segment.units);ok(m[11].start_ns>=11900000000);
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
       step(false,i%16?p.rows[i-1][3]:p.decisions[i/16],x[0]);
       if(i>=3)ok(t<=p.rows[i-3][5]);
    }
    step(true,p.close_ns,p.end_ns);prev=p.end_ns;
 }
 step(true,prev,d.end_ns);step(true,prev,d.end_ns);
 ok.equal(k,cp.length);ok.equal(j,m.length);
 const a=parts[0].start_ns,b=parts.at(-1).end_ns;
 const live=m.filter(x=>a<=x.start_ns&&x.sample_ns<=b);
 const e=compare(m,a,b);
 return {observations:j,dual:paired(d),checks:clients.length/2,within:live.length,flags4:live.filter(t=>t.flags&4).length,
   max_C:Math.max(...all.map(t=>t.C)),max_W:Math.max(...all.map(t=>t.W)),max_external:Math.max(...all.map(t=>t.external)),
   max_compute:Math.max(...all.map(t=>t.compute)),energy:e,rechecks:retry.length,clocks:stats(live.map(x=>x.clock)),
   max_gap_ns:Math.max(...m.slice(13,-1).map((t,i)=>t.e1_ns-m[12+i].e0_ns))};
}
function stats(v){
 const q=v.toSorted((a,b)=>a-b),k=q.length;let total=0n;for(let t of q)total+=BigInt(t);
 ok(total<=BigInt(Number.MAX_SAFE_INTEGER));
 return [k,q[0],q[(k-1)>>1]+q[k>>1],q.at(-1),Number(total)];
}
function rate(n,ns){return Number(OPS*BigInt(n))/ns/1000}
function windows(positions,dt,w){
 const ms=1e6,m=Math.floor(dt/ms)-w+1;ok(m>0);
 let i=0,j=0,low=1e9,high=-1,best=-1,worst=-1,hit=0;
 const threshold=required(ms*w),hist=new Map;
 for(let k=0;k<m;k++){
   while(i<positions.length&&positions[i]<k*ms)i++;
   while(j<positions.length&&positions[j]<(k+w)*ms)j++;
   const x=j-i;
   if(x<low){low=x;worst=k;}
   if(x>high){high=x;best=k;}
   if(x>=threshold)hit++;
   hist.set(x,(hist.get(x)||0)+1);
 }
 return {width_ms:w,starts:m,smallest:low,largest:high,earliest_min:worst,earliest_max:best,min_TOPS:rate(low,w*ms),
   max_TOPS:rate(high,w*ms),required:threshold,at_target:hit,counts:[...hist].sort((a,b)=>a[0]-b[0])};
}
function review(raw,decks){
 const d=JSON.parse(z.gunzipSync(raw)),mode=d.mode,host=mode==='rehearsal',long=mode==='duration';
 ok.equal(d.complete,true);ok.equal(d.series,sha(enc(plan)));ok.equal(d.tag,selection.candidate);
 ok.equal(d.negative,26);ok.equal(d.kind,host?'host':'device');
 fields(d,'mode kind tag series negative complete pilot segment'+(host?'':' samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'));
 if(long)ok(/^[a-f0-9]{64}$/.test(d.pilot));else ok.equal(d.pilot,null);
 const logs=decks?rebuild(decks,mode):null;
 const v=d.segment,rows=v.rows,n=rows.length;
 validate(v,host,mode,logs);
 const t=v.end_ns-v.start_ns;
 const result={mode,tag:d.tag,shots:n,words:n*WORDS,ns:t,record:v.record_hash,groups:n/16,pilot:d.pilot,
   duration_pass:null,ready:false,source:sha(raw)};
 if(host)return result;
 const stages=[8,9,10,11,12,13].map(k=>stats(rows.map(q=>q[k]))),event_ns=stages[2][4];
 const positions=rows.map(x=>x[7]-v.start_ns),monitor=instruments(d);
 const gaps=stats(rows.slice(1).map((r,i)=>r[5]-rows[i][5]-r[10]));
 const ready=monitor.energy.consistent===true&&monitor.energy.enough_coverage===true&&monitor.max_gap_ns<=plan.max_gap_ns;
 Object.assign(result,{ready,wall_TOPS:rate(n,t),kernel_TOPS:rate(n,event_ns),event_ns,monitor,required:required(t),
    startup_ns:v.boot_ns-v.start_ns,close_ns:v.end_ns-v.drain_ns,gaps,completions_before_1800:positions.filter(x=>x<1800e9).length,stages});
 if(long){
    result.windows=plan.windows_ms.map(w=>windows(positions,t,w));
    result.duration_pass=ready&&BigInt(n)*OPS>=3352000n*BigInt(t);
 }
 return result;
}
function same(x,y){
 if(x===y)return;
 if(typeof x==='number'&&!Number.isInteger(x))ok(Number.isFinite(y)&&Math.abs(x-y)<Math.max(1,Math.abs(x))*1e-12);
 else if(x!==null&&typeof x==='object'){
    ok.equal(Array.isArray(x),Array.isArray(y));
    ok.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());for(const k of Object.keys(x))same(x[k],y[k]);
 }else ok.equal(x,y);
}


function decks(a,b){return [fs.readFileSync(a),fs.readFileSync(b)];}
if(require.main===module){
 const argv=process.argv.slice(2);
 if(argv[0]==='--policy'){
   console.log('Policy',sha(enc(plan)+'\n'));
   if(argv.length===3){
      const q=decks(argv[1],argv[2]);
      for(let k of ['rehearsal','pilot','duration'])console.log(k,rebuild(q,k).length*16);
   }
 }else{
    ok.deepEqual(JSON.parse(read('policy74.json')),plan);
    ok.equal(argv.length,4);
    const source=fs.readFileSync(argv[0]),x=review(source,decks(argv[2],argv[3]));
    same(x,JSON.parse(fs.readFileSync(argv[1])));console.log('Verified',x.mode,x.shots,x.ns,x.ready,x.duration_pass);
 }
}
module.exports={plan,review,windows,stats,rebuild,same,required};
