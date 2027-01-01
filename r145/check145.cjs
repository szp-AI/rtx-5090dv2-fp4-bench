'use strict'
// Second implementation. Reuse the R107 host limits and replace its one compute stream by the full clock graph.
const fs=require('node:fs'),ok=require('node:assert/strict'),path=require('node:path'),zip=require('node:zlib')
const graph=require('./clock145.cjs'),root=graph.root
const old=require(root+'/r107/stream107.cjs'),prior=require(root+'/r124/check124.cjs')
const {sha,enc,fields,nat,periods,OPS,WORDS,stats,windows,rate,required,instruments,rebuild,same}=old
const local=name=>fs.readFileSync(path.join(__dirname,name))
const hash=x=>sha(enc(x))
const plan=fs.readFileSync(root+'/r143/plan143.json')
const arms=JSON.parse(plan).arms
function policy(){
 const man=fs.readFileSync(root+'/r144/SHA256SUMS')
 ok.equal(sha(man),'aeb5be900f3fecd34be2955001bf207aa1e7c2d295882829c2e8ec18eb310699')
 for(const row of String(man).trimEnd().split(/\r?\n/)){
    const [h,f]=row.split('  ');ok.equal(path.basename(f),f)
    ok.equal(sha(fs.readFileSync(root+'/r144/'+f)),h)
 }
 const files=Object.fromEntries(['base145.py','clock145.py','audit145.py'].map(f=>[f,sha(local(f))]))
 const expected={version:145,comparison:sha(plan),supervised:sha(man),files,protocol:prior.policy(),events:26,intervals:41,
    host_permille:1,pad_ps:2000000,order:'late',slots:6,in_flight:3,warmup_overlap:false,pilot:2048,pilot_strict_TOPS:'2311.7824',
    goal:3352,seconds:1800,window_step_ns:1,operation_count:Number(OPS),group:16,reservations_per_mode:1}
 const data=local('policy145.json')
 ok.equal(String(data),enc(expected)+'\n')
 return sha(data)
}
function profile(name,blocks){
 ok(['a60','a69','xv32O3'].includes(name))
 fields(blocks,name+' q0')
 for(const [k,n] of Object.entries(blocks)){
   const a=arms[k]
   ok(nat(n)&&n*a.nt<=1536&&n*a.min_registers<=65536&&n*170>=a.grid)
 }
 return {candidate:name,order:[name,'q0',name,name],blocks,arms:{q0:arms.q0,[name]:arms[name]}}
}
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
 }
 ok(q.at(-1)[5]<a[3]);return a[4];
}
function verify(raw,decks,decision,key,previous=null,example=false){
 const data=zip.gunzipSync(raw)
 const d=JSON.parse(data),mode=d.mode,host=mode==='rehearsal',long=mode==='duration'
 ok(Object.hasOwn(periods,mode)&&!(host&&example))
 fields(d,'mode kind tag series negative complete pilot segment selection blocks launches packets identity'+(host?'':' samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'))
 const kind=host?'host':example?'synthetic_timing':'device'
 ok.deepEqual([d.tag,d.complete,d.negative,d.series,d.kind],['late',true,26,key,kind])
 ok.deepEqual(d.selection,decision);ok.equal(host,decision===null)
 if(long){
    ok.equal(previous.mode,'pilot');ok.equal(previous.qualified,true);ok.equal(previous.kind,kind)
    ok.equal(previous.series,key);ok.equal(previous.selection,hash(decision));ok.equal(previous.source,d.pilot)
 }else{ok.equal(previous,null);ok.equal(d.pilot,null)}
 const v=d.segment,n=v.rows.length,t=v.end_ns-v.start_ns
 ok.equal(d.launches,host?0:n)
 if(host)ok.deepEqual([d.identity,d.packets,d.blocks],[null,[],0])
 else {
    fields(decision,'profile evidence')
    ok.match(decision.evidence,/^[0-9a-f]{64}$/)
    ok.deepEqual(decision.profile,profile(decision.profile.candidate,d.blocks))
 }
 const logs=example?Array.from({length:n/16},(_,i)=>Buffer.alloc(1664,i%251)):rebuild(decks,mode)
 validate(v,host,mode,logs)
 const out={kind,mode,series:key,selection:hash(decision),shots:n,words:n*WORDS,ns:t,launches:d.launches,blocks:d.blocks,
   record:v.record_hash,pilot:d.pilot,ready:false,qualified:null,duration_pass:null,all_1800s:null,source:sha(example?data:raw)}
 if(host)return out
 const identity=prior.identity(d.identity,d),monitor=instruments(d),g=monitor.energy
 const joint=graph.check(v.rows,v.decisions.at(-1),d.packets,decision.profile.candidate)
 const stages=[8,9,10,11,12,13].map(k=>stats(v.rows.map(x=>x[k])))
 const ready=g.consistent===true&&g.enough_coverage===true&&monitor.max_gap_ns<=1e9
 Object.assign(out,{ready,identity,monitor,joint,wall_TOPS:rate(n,t),required:required(t),ops:String(OPS*BigInt(n)),stages})
 if(long){
    const ts=v.rows.map(x=>x[7]-v.start_ns)
    out.windows=[1,10,60,300,900,1800].map(s=>windows(ts,t,s*1e9))
    out.duration_pass=ready&&BigInt(n)*OPS>=3352000n*BigInt(t)
    out.all_1800s=ready&&out.windows.at(-1).at_goal===out.windows.at(-1).origins
 }else out.qualified=ready&&BigInt(n)*OPS*10n>23117824n*BigInt(t)
 return out
}
module.exports={policy,profile,verify,validate,old}
