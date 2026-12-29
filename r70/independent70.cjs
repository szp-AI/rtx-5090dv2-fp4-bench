'use strict';
// Independent reconstruction of pages and chronological checks for the four schedules.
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
const test=obj('fixtures70.json','54de3ad02d948972b5385f2003881ca1483426d488ad8ad04ec1a7dca256c24a');
const design=obj('method70.json','7c5e44964f8c03215ed90dd660e4e448735d572d65dbc0e6eb51d6b115955bb8');
const info=obj(path.join(r,'r40/lock.json'),'08a2a426bb75e0c1a1bde64b12eb25d77201bc4ddadb667f05def7fe2b38d50a');
const data=obj(path.join(r,'r40/plan.json'),'a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20');
const q0=obj(path.join(r,'r61/host.json'),'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96').arms.q0;
const names=['base','late','copy','both'],orders=names.map((k,i)=>['warm',0,i,k,0,16]);
const code=['0132','1203','2310','3021'];
const seq=[...code,...[...code].reverse().map(c=>[...c].reverse().join(''))];
for(let j=0;j<8;j++)for(const i of seq[j])orders.push(['paired',j>>2,j%4,names[+i],16+48*j,48]);
const OPS=510n*8192n*65536n*128n*2n,WORDS=4177920;
ok.deepEqual(design,{orders,image:q0.image,native:data.native_binary,reference:info.manifest,
  flight:3,slots:6,group:16,logical_ops:Number(OPS),unique:400,checked_per_shot:WORDS,
  independent_readers:5,copy:['copy','both'],deferred:['late','both'],gain_basis_points:100,
  min_wins:6,required_halves:2,continuous:false});
const sources=Object.fromEntries(['scheme70.py','transfer70.py','testbed70.py','inspect70.py'].map(k=>[k,sha(read(k))]));
const logs=[],wires=new Set(),golds=new Set();
function le(n,len=8){const x=Buffer.alloc(len);if(len===4)x.writeUInt32LE(n);else x.writeBigUInt64LE(BigInt(n));return x}
ok.equal(test.pages.length,25);ok.equal(test.rows.length,25);
for(let j=0;j<25;j++){
 const b=Buffer.from(test.rows[j],'hex'),ctx=Buffer.from(info.context,'hex');
 ok.equal(b.length,1088);ok.equal(ctx.length,32);ok.equal(sha(b),test.pages[j]);
 const bin=[Buffer.from('SHOTLIST55_SHA256/1\0'),ctx,le(j),le(16*j),le(16,4),le(16*16711680)],proof=[];
 for(let i=0;i<16;i++){
    const w=b.subarray(i*64,i*64+32),g=b.subarray(i*64+32,i*64+64);
    wires.add(w.toString('hex'));golds.add(g.toString('hex'));
    bin.push(le(16*j+i),le(12552120),w,le(16711680),g);proof.push(w,g,g);
 }
 const f=b.subarray(1024,1056),index=b.subarray(1056);
 ok.equal(sha(Buffer.concat(bin)),index.toString('hex'));proof.push(f,f,index,index);
 logs.push(Buffer.concat(proof));ok.equal(logs[j].length,1664);
}
ok.equal(wires.size,400);ok.equal(golds.size,400);
const fields=(item,s)=>ok.deepEqual(Object.keys(item).sort(),s.split(' ').sort());
const nat=x=>Number.isSafeInteger(x)&&x>=0;
function validate(part,d,prev,host){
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
 ok.equal(cp.length,1686);ok(m[11].start_ns>=11900000000);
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
function stats(xs){
 const v=[...xs].sort((a,b)=>a-b),n=v.length;
 return [n,v[0],v[(n-1)>>1]+v[n>>1],v.at(-1),sum(v)];
}
const tops=(n,dt)=>Number(BigInt(n)*OPS)/dt/1000;
function table(parts){
 const scores={},eligible=[],duration=x=>x.end_ns-x.start_ns;
 for(const tag of names){
   const g=parts.filter(v=>v.run[3]===tag),s=g.map(duration),b=scores.base?.segments??s;
   ok.equal(g.length,8);
   const arr=g.flatMap(x=>x.rows),n=arr.length;
   const span=sum(s),core=sum(arr.map(x=>x[10])),steady=sum(g.map(x=>x.rows.at(-1)[5]-x.rows[0][5]));
   const gaps=g.flatMap(v=>v.rows.slice(1).map((row,j)=>row[5]-v.rows[j][5]-row[10]));
   ok(n===384&&gaps.length===376&&steady>0);
   const faster=s.filter((t,i)=>t<b[i]).length;
   const gains=[[0,8],[0,4],[4,8]].map(([i,j])=>[sum(b.slice(i,j)),sum(s.slice(i,j))]);
   const discard=s.map((v,i)=>[sum(b)-b[i],span-v]);
   if(tag!=='base'&&faster>=6&&gains.every(([x,y])=>100n*BigInt(x)>101n*BigInt(y))&&
      discard.every(([x,y])=>x>y))eligible.push(tag);
   scores[tag]={shots:n,wall_ns:span,core_ns:core,arrival_ns:steady,wall_TOPS:tops(n,span),event_TOPS:tops(n,core),
      operations_per_arrival_interval_TOPS:tops(gaps.length,steady),gaps:stats(gaps),stages:[8,9,10,11,12,13].map(i=>stats(arr.map(v=>v[i]))),
      startup:stats(g.map(v=>v.boot_ns-v.start_ns)),close:stats(g.map(x=>x.end_ns-x.rows.at(-1)[5])),
      segments:s,ratios:gains.map(([x,y])=>x/y),faster,leave_min:Math.min(...discard.map(([x,y])=>x/y))};
 }
 return {scores,eligible,complete_segments:parts.length,active_elapsed_ns:parts.at(-1).end_ns-parts[0].start_ns};
}
function audit(d){
 const host=d.kind==='host';
 fields(d,'kind method sources fixtures complete negative segments'+(host?'':' samples checkpoints rechecks client_checks seen final_check after_release end_ns'));
 ok(host||d.kind==='device');ok.equal(d.complete,true);ok.equal(d.negative,13);
 ok.equal(d.method,sha(enc(design)));ok.deepEqual(d.sources,sources);ok.equal(d.fixtures,sha(enc(test)));
 ok.equal(d.segments.length,host?4:36);
 let tail=0,n=0;
 for(const [i,x] of d.segments.entries()){tail=validate(x,orders[i],tail,host);n+=x.units}
 const score={validated_words:n*WORDS,shots:n,trial:d.kind,duration_result:null};
 if(!host){
    const monitor=instruments(d),stats=table(d.segments.slice(4));
    const power_pass=monitor.energy.consistent===true&&monitor.energy.enough_coverage===true;
    Object.assign(score,{stats,monitor,power_pass,follow_up:power_pass?stats.eligible:[]});
 }
 return score;
}
function same(x,y){
 if(x===y)return;
 if(typeof x==='number'&&!Number.isInteger(x))ok(Number.isFinite(y)&&Math.abs(x-y)<Math.max(1,Math.abs(x))*1e-12);
 else if(x!==null&&typeof x==='object'){
    ok.equal(Array.isArray(x),Array.isArray(y));
    ok.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());for(const k of Object.keys(x))same(x[k],y[k]);
 }else ok.equal(x,y);
}
function main(){
 const args=process.argv.slice(2);
 if(args[0]==='--test'){
    const o=JSON.parse(fs.readFileSync(0));ok.equal(o.synthetic,true);
    const x=audit(o.data);same(x,o.score);ok.deepEqual(x.follow_up,['both']);
    console.log('Synthetic transfer records validated.');
 }else if(args[0]==='--plan'){
    console.log('Schedule checked',orders.length,wires.size,sha(enc(design)));
 }else{
    ok(args.length===0||args.length===2);
    const b=args.length?fs.readFileSync(args[0]):read('capture70.json.gz');
    const x=audit(JSON.parse(z.gunzipSync(b)));x.source=sha(b);
    const y=JSON.parse(args.length?fs.readFileSync(args[1]):read('analysis70.json'));
    same(x,y);console.log('Transfer',x.trial,x.shots,x.validated_words,x.follow_up??[]);
 }
}
module.exports={audit,validate,table,same};
if(require.main===module)main();
