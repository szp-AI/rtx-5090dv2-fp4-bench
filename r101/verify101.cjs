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
const r97='965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb',r99='7a969b63b3db559c70d26f89869083936f375727c93743613ab05a537c5cae85';
for(const [n,h] of [[97,r97],[99,r99]]){
 const index=read(root+'r'+n+'/SHA256SUMS');same(sha(index),h);
 for(let v of index.toString().trimEnd().split('\n')){
    const [s,f]=v.split('  ');same(path.basename(f),f);same(sha(read(root+'r'+n+'/'+f)),s);
 }
}
const base=['q0','xv32O3'],extra=['s04','s08','s16','s32','alt8','grp8'],words=4177920;
const programs=['route101','plan101','verify101','proof101','effects101','run101','study101'];
const code=Object.fromEntries(programs.map(n=>[n+'.py',sha(read(n+'.py'))]));
function derive(){
 const a=source.plan(),arms=Object.fromEntries(base.map(k=>[k,a.arms[k]]));
 const selected=JSON.parse(read(root+'r99/selection99.json')).chosen;
 for(let k of extra){
    const v=selected[k],parts=+k.replace(/\D/g,''),width=k.startsWith('s')?1:2;
    const grid=4080/width;
    same(v.case,[1,width,parts,k==='grp8'?'group':'linear',128,'-O3']);
    same([v.grid,v.threads,v.per_job_adds],[grid,256,words*(parts-1)]);
    arms[k]={case:v.case,image:v.digest,reg:v.registers,grid,nt:256,width,warps:32640/width,parts,final_adds:words*(parts-1)};
 }
 const vectors=scale.planned.cases.map(v=>v.hashes);
 const order=vectors.flatMap((buf,i)=>[1,32768].flatMap((n,r)=>[...base,...extra].map((k,j)=>
  [r?'long':'short',i,j,k,arms[k].grid,arms[k].nt,n,buf[r+2]])));
 const markers=JSON.parse(read(root+'r99/labels99.json'));
 for(let [j,k] of extra.entries()){
    const {parts,grid,nt}=arms[k];
    const m=markers.rows.find(t=>t.parts===parts);
    const match=parts===32?[65536,131071,196606]:[65536,65535+2**parts];
    for(let [i,c] of match.entries()){
       const buf=Buffer.alloc(4);buf.writeFloatLE(c);
       const h=sha(Buffer.alloc(words*4,buf));
       same(m.output_digests[i],h);
       order.push(['marked',16,j,k,grid,nt,32768+i,h]);
    }
 }
 const inputs=[...vectors.map(x=>x.slice(0,2)),markers.inputs];
 const raw=read('route101.json'),route=sha(raw);
 same(route,'df49ff345cd88c082c95002556c2497794783eea1bc4796ceebae61e5cfeac2d');
 const samples=JSON.parse(raw).samples;
 same(samples.length,28);
 for(const [i,v] of samples.entries()){
    same([v.segment,v.index],[Math.floor(i/7),i%7]);
    inputs.push(v.hashes.slice(0,2));
    for(const t of [0,1])for(const [j,k] of [...base,...extra].entries()){
       order.push([t?'addr_long':'addr_short',17+i,j,k,arms[k].grid,arms[k].nt,t?32768:1,v.hashes[2+t]]);
    }
 }
 return {r97,r99,route,arms,order,words,inputs,speed_credit:0};
}
const q=derive(),ids=hash(q),roster=q.order;
same(ids,'1cf47169463218cd8b32c4719af842e22b751854203ec4a716d7430401cde24f');
function capacity(x){
 same(Object.keys(x).sort(),Object.keys(q.arms).sort());
 for(let k of Object.keys(q.arms)){
    const {nt,reg,grid,width}=q.arms[k],v=x[k];
    ok(nat(v)&&v*nt>0&&v*nt<=1536&&v*nt*reg<=65536&&nt*grid*width===1044480);
    ok(base.includes(k)?v*170===grid:v*170<grid);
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


function checkRows(d){
 const rows=d.rows;
 same(rows.length,717);
 capacity(d.device_capacity);
 same(d.input_readback,q.inputs.flat());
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
 fields(d,'plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks');
 same([d.plan,d.complete],[ids,true]);same(d.code,code);
 checkRows(d);
 const m=d.samples;
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['long','addr_long']);
 const pairedRequests=m.flatMap((v,i)=>(v.retry_bad?[0,1,1,0]:[0,1]).map(x=>[i,x]));
 same(d.client_checks,pairedRequests);
 ok(m.every(r=>r.W>0)&&d.rechecks.every(v=>v[3].W>0&&v[4].W>0));
 const l=m.findLastIndex(x=>x.sample_ns<=d.rows[0].include_start),r=m.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns);
 const gap=Math.max(...m.slice(13,-1).map((x,i)=>x.e1_ns-m[12+i].e0_ns));
 ok(gap<=1e9);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,bracket:[l,r],
    bracket_W:2e6*(m[r].delta_mJ-m[l].delta_mJ)/(m[r].e0_ns+m[r].e1_ns-m[l].e0_ns-m[l].e1_ns),
    max_gap_ns:Math.max(...m.slice(1).map((x,i)=>x.start_ns-m[i].start_ns)),power_certified:false,rechecks:d.rechecks.length};
 near({calls:717,words:717*words,by_branch:[128*words,128*words,13*words,224*words,224*words],programs:8,configurations:8,final_inputs:90,
   monitor:coverage,dual:paired(d),pairs:pairedRequests.length/2,samples:m.length,internal_gap:gap,error_words:0,
   boundaries:true,throughput:null,source_sha256:sha(b)},j);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(!args.length)console.log(ids,roster.length,words*717);
 else if(args.length===1&&args[0]==='--pipe'){
    const [v,j]=JSON.parse(fs.readFileSync(0,'utf8')),b=Buffer.from(v,'base64');
    ok.throws(()=>assess(b,j));assess(b,j,true);
    const d=JSON.parse(z.gunzipSync(b));
    let n=0;
    for(const row of d.rows){
        for(let [key,value] of Object.entries({phase:'bad',tag:'bad',result:d.rows[row.phase==='marked'?0:256].result,
            grid:0,nt:0,errors:1,words:1,boundaries:1,rounds:16384,side:99})){
           const prev=row[key];row[key]=value;
           try{ok.throws(()=>checkRows(d));n++}finally{row[key]=prev}
        }
    }
    console.log('R101 simulated record, rejected modified rows',n);
 }else{
    same(args.length,2);assess(fs.readFileSync(args[0]),JSON.parse(fs.readFileSync(args[1])));
    console.log('R101 verified scale and reduction outputs. No speed credited.');
 }
}
module.exports={assess,checkRows,roster,q,capacity,code,ids};
