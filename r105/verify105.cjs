'use strict';
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path'),ok=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex'),same=ok.deepStrictEqual;
const read=p=>fs.readFileSync(path.resolve(__dirname,p));
const root=fs.existsSync(path.resolve(__dirname,'../r96'))?'../':'../release/';
const fields=(r,k)=>same(Object.keys(r).sort(),k.split(' ').sort());
const nat=v=>Number.isSafeInteger(v)&&v>=0;
const norm=v=>Array.isArray(v)?v.map(norm):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,norm(v[k])])):v;
function near(q,v){
 if(typeof q==='number'&&!Number.isSafeInteger(q)){
    ok(Number.isFinite(v)&&Math.abs(q-v)<=1e-12*Math.max(1,Math.abs(q)));return;
 }
 if(q===null||typeof q!=='object'){ok.equal(q,v);return}
 same(Object.keys(q).sort(),Object.keys(v).sort());for(let k of Object.keys(q))near(q[k],v[k]);
}

const hash=v=>sha(JSON.stringify(norm(v)));
const scale=require(root+'r97/verify97.cjs'),source=require(root+'r96/check96.cjs');
const r97='965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb',r104='f60085cf91413e4281de8f88ba9da5bb7389e43586442c0d23141d12dc941bab',r101='cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e';
for(const [n,h] of [[97,r97],[104,r104],[101,r101]]){
 const index=read(root+'r'+n+'/SHA256SUMS');same(sha(index),h);
 for(let v of index.toString().trimEnd().split('\n')){
    const [s,f]=v.split('  ');same(path.basename(f),f);same(sha(read(root+'r'+n+'/'+f)),s);
 }
}
const base=['q0','xv32O3'],extra=['carry','scalar'],words=4177920;
const programs=['trail105','plan105','verify105','proof105'];
const code=Object.fromEntries(programs.map(k=>[k+'.py',sha(read(k+'.py'))]));
const design=sha(read(root+'r104/design104.json')),labels=sha(read(root+'r104/labels104.json'));
const r=require(root+'r104/check104.cjs'),enc=r.design(),trail=JSON.parse(read('mixed105.json'));
const mixed='7e23f4e8ac9a853e1c45d237dc9fbd8a859a440be94a45d4739c18f0abdd9f93';
const chains=['c16','c24','c31','c32','c64','d32'];
function derive(){
 const cases=[],v=source.plan().arms,arms=Object.fromEntries(base.map(k=>[k,v[k]]));
 const images=JSON.parse(read(root+'r104/images104.json'));
 r.inventory(images,enc);
 for(let k of extra){
    const {reg,nt,image}=images.images[k];
    arms[k]={grid:510,nt,reg,image,width:16,warps:2040};
 }
 const first=scale.planned.cases.map(x=>x.hashes),other=JSON.parse(read(root+'r101/route101.json')).samples;
 const hdr=JSON.parse(read(root+'r104/labels104.json'));
 for(const [i,x] of first.entries())for(const n of [1,32768])for(const [j,k] of [...base,...extra].entries()){
    cases.push([n===1?'layout':'scale',i,j,k,k,n,'clear',x[n===1?2:3]]);
 }
 for(const [i,x] of other.entries()){
    for(let n of [1,32768])for(const [j,k] of base.entries())cases.push(['control',i+16,j,k,k,n,'clear',x.hashes[n===1?2:3]]);
    same(hdr.coordinates[i].slice(0,2),[x.segment,x.index]);
    for(let k of extra)for(let n of hdr.sizes[k]){
       let group=hdr.coordinates[i][2][hdr.lengths.indexOf(n)];
       for(let j of [0,1,2])cases.push(['signed',i+16,j,k,k,n,['clear','plus','minus'][j],group[j]]);
    }
 }
 same(sha(read('mixed105.json')),mixed);
 const planargs=Object.fromEntries(chains.map(t=>[t,enc.arguments[t]]));
 let a=0;
 for(let [i,t] of chains.entries()){
    let done=0;
    for(let [j,[n,h]] of planargs[t].entries()){
       const k=(i*3+j*5)%28;
       const x=trail.rows[a++];
       done+=n*2;same(x.slice(0,6),[t,j,k,n,h,done]);
       cases.push(['mixed',16+k,j,enc.functions[t],t,n,j?'keep':'clear',x[6]]);
    }
    same(done,65536);
 }
 same([a,trail.rows.length,trail.words,trail.device_run,trail.ops_credited],[199,199,199*words,false,0]);
 for(let [i,x] of first.entries())for(let [j,t] of chains.entries()){
    cases.push(['chain',i,j,enc.functions[t],t,32768,'full',x[3]]);
 }
 same(cases.length,1543);
 return {r104,r97,design,labels,mixed,arms,cases,arguments:planargs,
    inputs:first.concat(other.map(x=>x.hashes)).map(row=>row.slice(0,2)),
    initial_c:hdr.input_digests,words,speed_credit:0};
}
function proofOfPrefixes(){
 const basis=require(root+'r104/labels104.cjs').basis;
 const panels=Array.from({length:7},(_,j)=>basis(j));
 const fp=new Float32Array(words);
 for(const [tag,k,i,n,carry,done,h] of trail.rows){
    if(!carry)fp.fill(0);
    const x=panels[i%7],factor=n/2;
    for(let a=0;a<words;a++)fp[a]+=factor*x[a];
    same(sha(fp),h);
 }
 console.log('Matched all 199 mixed inputs and',199*words,'prefix words');
}
const q=derive(),ids=hash(q),roster=q.cases;
same(ids,'071d840e49bbad78adf71da95d755165f55ab4e6294bb25905796d064472e1ee');
function capacity(x){
 same(Object.keys(x).sort(),Object.keys(q.arms).sort());
 for(let k of Object.keys(q.arms)){
    const {nt,reg,grid,width}=q.arms[k],v=x[k];
    ok(nat(v)&&v*nt>0&&v*nt<=1536&&v*nt*reg<=65536&&nt*grid*width===1044480);
    ok(base.includes(k)?v*170===grid:v*170>=grid);
 }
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



const keys='phase index slot tag series rounds state result grid nt launches words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns';
function verifyRow(v,i,prev){
 fields(v,keys);
 const row=roster[i];
 same(keys.split(' ').slice(0,8).map(k=>v[k]),row);
 const a=q.arms[v.tag],n=v.phase==='chain'?q.arguments[v.series].length:1;
 same([v.grid,v.nt,v.launches,v.words,v.errors,v.boundaries],[a.grid,a.nt,n,words,0,true]);
 for(const k of ['include_start','begin_ns','end_ns','checked_ns','wall_ns','event_ns'])ok(nat(v[k]));
 ok(v.include_start<110e9&&prev<v.include_start&&v.include_start<v.begin_ns&&v.begin_ns<v.end_ns&&v.end_ns<v.checked_ns&&v.checked_ns<116e9);
 same(v.wall_ns,v.end_ns-v.begin_ns);
 ok(v.wall_ns<1400e6&&v.event_ns>0&&v.event_ns<1200e6);
}
function checkRows(d){
 capacity(d.device_capacity);
 same(d.input_readback,q.inputs.flat());
 same(d.rows.length,roster.length);
 let prev=0,launches=0;
 for(const [i,v] of d.rows.entries()){
    verifyRow(v,i,prev);
    launches+=v.launches;prev=v.checked_ns;
 }
 same(launches,4631);
}
function assess(b,j,fixture=false){
 const d=JSON.parse(z.gunzipSync(b));
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(d,'plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks');
 same([d.plan,d.complete],[ids,true]);same(d.code,code);
 checkRows(d);
 const m=d.samples;
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['scale','signed','mixed','chain']);
 const pairedRequests=m.flatMap((v,i)=>(v.retry_bad?[0,1,1,0]:[0,1]).map(x=>[i,x]));
 same(d.client_checks,pairedRequests);
 ok(m.every(r=>r.W>0)&&d.rechecks.every(v=>v[3].W>0&&v[4].W>0));
 const l=m.findLastIndex(x=>x.sample_ns<=d.rows[0].include_start),r=m.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns);
 const gap=Math.max(...m.slice(13,-1).map((x,i)=>x.e1_ns-m[12+i].e0_ns));
 ok(gap<=1e9);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,bracket:[l,r],
    bracket_W:2e6*(m[r].delta_mJ-m[l].delta_mJ)/(m[r].e0_ns+m[r].e1_ns-m[l].e0_ns-m[l].e1_ns),
    max_gap_ns:Math.max(...m.slice(1).map((x,i)=>x.start_ns-m[i].start_ns)),power_certified:false,rechecks:d.rechecks.length};

 const counts={};for(let r of roster)counts[r[0]]=(counts[r[0]]||0)+1;
 near({plan:ids,counts,launches:4631,results:1543,output_words:1543*words,throughput:null,
    programs:4,final_inputs:88,checked_initials:672,monitor:coverage,dual:paired(d),pairs:pairedRequests.length/2,
    samples:m.length,internal_gap:gap,error_words:0,boundaries:true,source_sha256:sha(b)},j);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(!args.length)console.log(ids,roster.length,words*roster.length);
 else if(args.length===1&&args[0]==='--mixed')proofOfPrefixes();
 else if(args.length===1&&args[0]==='--pipe'){
    const [v,j]=JSON.parse(fs.readFileSync(0,'utf8')),b=Buffer.from(v,'base64');
    ok.throws(()=>assess(b,j));assess(b,j,true);
    const d=JSON.parse(z.gunzipSync(b));
    let n=0;
    for(const [i,row] of d.rows.entries()){
       for(const [key,value] of Object.entries({phase:'bad',tag:'bad',result:'0'.repeat(64),state:'wrong',series:'bad',
            grid:0,nt:0,errors:1,words:1,boundaries:1,rounds:0,slot:100,launches:0,checked_ns:0,event_ns:0})){
           ok.throws(()=>verifyRow({...row,[key]:value},i,i?d.rows[i-1].checked_ns:0));n++;
       }
    }
    console.log('R105 simulated record, rejected modified rows',n);
 }else{
    same(args.length,2);assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
    console.log('R105 verified every carry and scale output. No speed credited.');
 }
}
module.exports={assess,checkRows,roster,q,capacity,code,ids};