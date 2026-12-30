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
const scale=require('./verify97.cjs'),source=require(root+'r96/check96.cjs');
same(sha(read(root+'r96/SHA256SUMS')),'ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11');
same(sha(read(root+'r82/SHA256SUMS')),'9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f');
const small=['m2l','m2h','m2e','m4l','m4h','m4e'],words=4177920;
function derive(){
 const a=source.plan(),identity={},configurations=[];
 const others=JSON.parse(read(root+'r82/selection82.json')).arms;
 const ctr=JSON.parse(read(root+'r61/host.json')).arms.c8x64;
 for(let k of [...a.tags,'c8x64',...small]){
    if(small.includes(k)){
       const v=others[k].query;
       identity[k]=[510,256,v.regs,v.cubin,8];
       for(let u of [64,128,256])configurations.push([k,130560/u,u]);
    }else{
       const v=k==='c8x64'?{...ctr,width:4}:a.arms[k];
       identity[k]=[v.grid,v.nt,v.reg,v.image,v.width];configurations.push([k,v.grid,v.nt]);
    }
 }
 const digests=scale.planned.cases.map(v=>v.hashes);
 return {identity,configurations,r96:hash(a),witness:sha(read('witness97.json')),digests,words,length:[1,32768],speed_test:false};
}
const q=derive(),ids=hash(q);
same(ids,'ab370f2e9649656a96f13891e695fadfa204490681cfc50e38cf3d1ccd97f39d');
const roster=q.digests.flatMap((buf,i)=>q.length.flatMap((n,k)=>q.configurations.map(([tag,grid,nt],j)=>
  [k?'long':'short',i,j,tag,grid,nt,n,buf[k+2]])));
same(hash(roster),'631fa87720ed9eb8b3a926ad8cd81686809503d3666ab3fdac8a29db9ca1f921');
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


function checkRows(d){
 const cap={},rows=d.rows;
 same([d.capacity.length,rows.length],[27,864]);
 for(const [j,[k,g,t]] of q.configurations.entries()){
    const [n,u,r,h,w]=q.identity[k],limit=d.capacity[j];
    ok(nat(limit)&&limit*170>=g&&limit*t*r<=65536&&limit*t<=1536&&g*t*w===1044480);
    if(!small.includes(k))same(limit*170,g);
    if(u===t){same(g,n);cap[k]=limit}
 }
 same(cap,d.device_capacity);
 same(d.input_readback,q.digests.flatMap(x=>x.slice(0,2)));
 let prior=0;
 for(let [j,r] of rows.entries()){
    fields(r,'phase index side tag count include_start begin_ns end_ns checked_ns event_ns wall_ns words errors boundaries grid nt rounds result');
    for(let k in r)if(!['phase','tag','result','boundaries'].includes(k))ok(nat(r[k]));
    same([r.phase,r.index,r.side,r.tag,r.grid,r.nt,r.rounds,r.result],roster[j]);
    same([r.count,r.words,r.boundaries,r.errors],[1,words,true,0]);
    const {include_start:a,begin_ns:b,end_ns:e,checked_ns:t}=r;
    ok(prior<a&&a<b&&b<e&&e<t&&a<1e11&&e-b===r.wall_ns&&r.wall_ns<14e8&&r.event_ns>0&&r.event_ns<12e8);
    prior=t;
 }
}
function assess(b,j,fixture=false){
 const d=JSON.parse(z.gunzipSync(b));
 if(fixture){same(d.fixture,true);delete d.fixture}
 fields(d,'plan code complete capacity device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks');
 same([d.plan,d.complete],[ids,true]);same(d.code,Object.fromEntries(['witness97','plan97','run97','study97'].map(k=>[k+'.py',sha(read(k+'.py'))])));
 checkRows(d);
 const m=d.samples;
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['long']);
 const pairedRequests=m.flatMap((v,i)=>(v.retry_bad?[0,1,1,0]:[0,1]).map(x=>[i,x]));
 same(d.client_checks,pairedRequests);
 ok(m.every(r=>r.W>0)&&d.rechecks.every(v=>v[3].W>0&&v[4].W>0));
 const l=m.findLastIndex(x=>x.sample_ns<=d.rows[0].include_start),r=m.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns);
 const gap=Math.max(...m.slice(13,-1).map((x,i)=>x.e1_ns-m[12+i].e0_ns));
 ok(gap<=1e9);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,bracket:[l,r],
    bracket_W:2e6*(m[r].delta_mJ-m[l].delta_mJ)/(m[r].e0_ns+m[r].e1_ns-m[l].e0_ns-m[l].e1_ns),
    max_gap_ns:Math.max(...m.slice(1).map((x,i)=>x.start_ns-m[i].start_ns)),power_certified:false,rechecks:d.rechecks.length};
 near({calls:864,words:864*words,by_branch:[432*words,432*words],programs:15,configurations:27,final_inputs:32,
   monitor:coverage,dual:paired(d),pairs:pairedRequests.length/2,samples:m.length,internal_gap:gap,error_words:0,
   boundaries:true,throughput:null,source_sha256:sha(b)},j);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(!args.length)console.log(ids,roster.length,words*864);
 else if(args.length===1&&args[0]==='--pipe'){
    const [v,j]=JSON.parse(fs.readFileSync(0,'utf8')),b=Buffer.from(v,'base64');
    ok.throws(()=>assess(b,j));assess(b,j,true);
    const d=JSON.parse(z.gunzipSync(b));
    let n=0;
    for(let k=0;k<27;k++)for(let i of [0,27,810,837]){
        const row=d.rows[i+k];
        for(let [key,value] of Object.entries({phase:'bad',tag:'bad',result:q.digests[row.index][2+(row.rounds===1)],
            grid:0,nt:0,errors:1,words:1,boundaries:1,rounds:16384,side:99})){
           const prev=row[key];row[key]=value;
           try{ok.throws(()=>checkRows(d));n++}finally{row[key]=prev}
        }
    }
    console.log('R97 simulated record, rejected modified rows',n);
 }else{
    same(args.length,2);assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
    console.log('R97 verified both launch branches. No speed credited.');
 }
}
module.exports={assess,checkRows,roster,q};
