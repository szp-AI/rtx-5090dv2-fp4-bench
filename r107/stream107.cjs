'use strict';
// Queue and dual-meter invariants adapted from R74. Independent R107 framing and window counts.
const fs=require('node:fs'),crypto=require('node:crypto'),ok=require('node:assert/strict');
const path=require('node:path'),z=require('node:zlib');
const r=fs.existsSync(path.join(__dirname,'../r40'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../release');
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
function locked(f,h){const b=read(f);ok.equal(sha(b),h);return b}
function obj(k,h){return JSON.parse(locked(k,h))}
// Decimal study keys must follow lexical order even inside a plain JavaScript object.
function enc(x){
 if(Array.isArray(x))return '['+x.map(enc).join(',')+']';
 if(x!==null&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+enc(x[k])).join(',')+'}';
 return JSON.stringify(x);
}
const scope=path.join(r,'r64/power_interval.cjs');
locked(scope,'f3b82181c9925868c1a52a90108e18ad6a978f93b4d6741d8900946d76ba033a');
const {compare}=require(scope);
const OPS=510n*8192n*65536n*128n*2n,WORDS=4177920;
const plan_hashes=['a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20','c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'];
const prevRefs=['0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39','f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'];
const prevSeed=['r40/plan.json','r66/plan0.json'].map((k,i)=>obj(path.join(r,k),plan_hashes[i]));
function required(x){return Number((BigInt(x)*3352000n+OPS-1n)/OPS)}
function le(n,len=8){const x=Buffer.alloc(len);if(len===4)x.writeUInt32LE(n);else x.writeBigUInt64LE(BigInt(n));return x}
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
    ok(n<=170048&&dt>=1800e9&&dt<1803e9);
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
function same(x,y){
 if(x===y)return;
 if(typeof x==='number'&&!Number.isInteger(x))ok(Number.isFinite(y)&&Math.abs(x-y)<Math.max(1,Math.abs(x))*1e-12);
 else if(x!==null&&typeof x==='object'){
    ok.equal(Array.isArray(x),Array.isArray(y));
    ok.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());for(const k of Object.keys(x))same(x[k],y[k]);
 }else ok.equal(x,y);
}


const periods={rehearsal:[0,32],pilot:[32,1056],duration:[1056,86080]};
const digest=b=>crypto.createHash('sha256').update(b).digest();
function context(p){
 const labels=[p.id,'NO_GPU_SYNTHETIC_HOST_ONLY',p.native_source,[p.seed,p.nonce,p.input_bytes,p.wire],
   [p.host_source,'transform-v1',p.words],[p.shots,p.period_ns,p.model_delay_ns,p.mode],
   [p.scope,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']];
 return digest(Buffer.concat([Buffer.from('CTX55/1\0'),...labels.map(x=>digest(JSON.stringify(x))),le(86080),le(16,4)]));
}
function packet(data,ctx,j,record){
 const part=data.subarray(1088*j,1088*(j+1)),full=part.subarray(1024,1056),batch=part.subarray(1056);
 const bytes=[Buffer.from('SHOTLIST55_SHA256/1\0'),ctx,le(j),le(16*j),le(16,4),le(16*16711680)],wire=[];
 for(let i=0;i<16;i++){
    const a=part.subarray(i*64,i*64+32),b=part.subarray(i*64+32,i*64+64);
    bytes.push(le(16*j+i),le(12552120),a,le(16711680),b);
    if(record)record(a,b);wire.push(a,b,b);
 }
 ok.deepEqual(digest(Buffer.concat(bytes)),batch);
 wire.push(full,full,batch,batch);return Buffer.concat(wire);
}
function verifyNew(decks){
 const info=JSON.parse(read('decks107.json'));
 ok.equal(decks.length,2);ok.deepEqual(prevRefs,info.comparison);
 return info.decks.map(({plan:p,context:hdr,manifest,length},i)=>{
    const {id,seed,nonce}=p;ok(/^[0-9a-f]{64}$/.test(id));ok(nat(seed)&&seed<2**31&&nat(nonce)&&nonce<2**26);
    ok.deepEqual({...prevSeed[0],id,seed,nonce},p);
    ok.equal(length,5853440);ok.equal(decks[i].length,length);ok.equal(sha(decks[i]),manifest);
    const h=context(p);ok.equal(h.toString('hex'),hdr);return h;
 });
}
function rebuild(decks,mode,record=null){
 const [a,b]=periods[mode],keys=verifyNew(decks),logs=[];
 for(let j=a/16;j<b/16;j++)for(let h=0;h<2;h++)logs.push(packet(decks[h],keys[h],j,record));
 ok.equal(logs.length*16,(b-a)*2);
 return logs;
}
function reference(decks,prior){
 const index=JSON.parse(read('decks107.json'));
 ok.deepEqual(prior.map(sha),prevRefs);
 for(const name of ['id','seed','nonce'])ok.equal(new Set([...prevSeed,...index.decks.map(v=>v.plan)].map(v=>v[name])).size,4);
 const inputs=new Set(),outputs=new Set();
 function add(x,y){
    const a=x.toString('hex'),b=y.toString('hex');
    ok(!inputs.has(a)&&!outputs.has(b));inputs.add(a);outputs.add(b);
 }
 for(let h=0;h<2;h++){
    const key=context(prevSeed[h]);for(let i=0;i<5380;i++)packet(prior[h],key,i,add);
 }
 const streams={},stages={};
 for(const [mode,[a,b]] of Object.entries(periods)){
   const blocks=rebuild(decks,mode,add);stages[mode]=blocks.length*16;
   streams[mode]={jobs:blocks.length*16,groups:blocks.length,first:[0,a],last:[1,b-1],
      total:sha(Buffer.concat(blocks)),pages:sha(Buffer.concat(blocks.map(digest)))};
 }
 ok.deepEqual(index,{comparison:prevRefs,decks:index.decks,distinct_input:344320,distinct_output:344320,
    full_shots:172160,device:false,stages,streams,physical_panels:172160*510});
 ok.equal(inputs.size,index.distinct_input);ok.equal(outputs.size,index.distinct_output);
 return [inputs.size,outputs.size,stages];
}
function windows(times,elapsed,width){
 const last=elapsed-width;ok(nat(last)&&width>0&&times.length>0);
 ok(times.every((v,k)=>nat(v)&&v<elapsed&&(!k||times[k-1]<=v)));
 let begin=0,end=0,start=0,counts=new Map(),found=new Map(),met=0;
 const goal=required(width);
 while(start<=last){
    while(begin<times.length&&times[begin]<start)begin++;
    while(end<times.length&&times[end]<start+width)end++;
    const next=Math.min(last+1,(times[begin]??Infinity)+1,(times[end]??Infinity)+1-width);
    const count=end-begin;ok(count>=0&&next>start);
    if(!found.has(count))found.set(count,start);
    counts.set(count,(counts.get(count)??0)+next-start);
    if(count>=goal)met+=next-start;start=next;
 }
 const d=Array.from(counts).sort((a,b)=>a[0]-b[0]);
 ok.equal(d.reduce((n,[k,v])=>n+v,0),last+1);
 const lo=d[0][0],hi=d.at(-1)[0];
 return {width_ns:width,origins:last+1,required:goal,smallest:lo,largest:hi,first_min_ns:found.get(lo),
    first_max_ns:found.get(hi),min_TOPS:rate(lo,width),max_TOPS:rate(hi,width),at_goal:met,distribution:d};
}
module.exports={enc,sha,r,read,OPS,WORDS,periods,stats,rate,fields,nat,required,reference,rebuild,windows,
    validate,instruments,same,context,packet};
