'use strict';
// Alternative concurrency integral. If c(t) intervals overlap at t, the sum
// of max(0,end[j]-start[j+k-1]) over independently sorted endpoints is the
// integral of max(0,c(t)-k+1). Second differences give the exact histogram.
const fs=require('node:fs'),path=require('node:path'),gzip=require('node:zlib'),assert=require('node:assert/strict');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const raw=p=>fs.readFileSync(path.join(__dirname,p+'.json'));
const sum=a=>a.reduce((x,y)=>x+y,0);
function histogram(intervals,n,last){
 const [a,b]=[0,1].map(i=>intervals.map(t=>t[i]).sort((x,y)=>x-y));
 const layers=[sum(b)-sum(a)+last];
 for(let k=1;k<=n+2;k++){
   let v=0;
   for(let j=0;j+k-1<a.length;j++)v+=Math.max(0,b[j]-a[j+k-1]);
   layers.push(v)
 }
 assert.equal(layers[n+1],0);
 const h=layers.slice(0,n+1).map((v,i)=>v-2*layers[i+1]+layers[i+2]);
 assert(h.every(v=>v>=0));assert.equal(sum(h),last);return h
}
function group(rows,w,n,units){
 assert.equal(rows.length,n*units);assert.equal(n%w,0);
 const sets=new Map();let window=0,block_ns=0,entry_ns=0,exit_ns=0,max_entry_ns=0,max_exit_ns=0;
 assert.equal(Math.min(...rows.map(x=>x[2])),0);
 for(let start=0;start<rows.length;start+=w){
    const k=rows[start][0];
    if(!sets.has(k))sets.set(k,[[],[]]);
    const [warps,blocks]=sets.get(k);
    let a=2e9,b=0,c=2e9,d=0;
    for(let j=start;j<start+w;j++){
       const [first,final,x,y,ticks]=rows[j];
       assert(k===first&&first===final&&x>=0&&x<y&&y<2e9&&ticks>0);
       a=Math.min(a,x);b=Math.max(b,x);c=Math.min(c,y);d=Math.max(d,y);
       warps.push([x,y])
    }
    assert(c>b);blocks.push([b,c]);window=Math.max(window,d);
    block_ns+=d-a;entry_ns+=b-a;exit_ns+=d-c;
    max_entry_ns=Math.max(max_entry_ns,b-a);max_exit_ns=Math.max(max_exit_ns,d-c)
 }
 assert.equal(sets.size,units);
 const counts_ns=Array(n+1).fill(0);let whole_block_sm_ns=0;
 for(const [warps,blocks] of sets.values()){
    assert.equal(warps.length,n);
    const hist=histogram(warps,n,window);
    for(let j=0;j<=n;j++)counts_ns[j]+=hist[j];
    whole_block_sm_ns+=window-histogram(blocks,n/w,window)[0];
 }
 return {counts_ns,whole_block_sm_ns,block_ns,entry_ns,exit_ns,max_entry_ns,max_exit_ns}
}
function derive(folder){
 const data=name=>gzip.gunzipSync(fs.readFileSync(path.join(folder,name+'.gz')));
 const doc=JSON.parse(data('markers.json')),buf=data('warps.bin'),images=JSON.parse(raw('warp_compile'));
 assert.equal(doc.trace,sha(buf));assert(doc.complete);assert.equal(doc.rows.length,80);
 let pos=0;
 const out={};
 for(const [i,r] of doc.rows.entries()){
    if(!r.tag.endsWith('_m'))continue;
    const a=images[r.tag],tag=r.tag.slice(0,-2),w=a.nt/32,n=doc.capacity[r.tag]*w;
    const batch=buf.subarray(pos,pos+a.warps*32);pos+=batch.length;
    assert.equal(r.digest,sha(batch));assert.equal(a.warps,n*170);
    if(i<16)continue;
    assert(r.phase==='forward'||r.phase==='reverse');
    const rows=[];
    for(let j=0;j<batch.length;j+=32){
       const v=[batch.readUInt32LE(j),batch.readUInt32LE(j+4)];
       for(const ix of [8,16,24])v.push(Number(batch.readBigUInt64LE(ix+j)));
       assert(v.every(Number.isSafeInteger));rows.push(v)
    }
    if(!out[tag])out[tag]=[];
    out[tag].push(group(rows,w,n,170))
 }
 assert.equal(pos,buf.length);return out
}
function analyze(cases){
 const prior=JSON.parse(raw('warp_cycles')),images=JSON.parse(raw('warp_compile'));
 assert.deepEqual(Object.keys(cases).sort(),Object.keys(prior.cases).sort());
 const output={};
 for(const [k,v] of Object.entries(cases)){
    const m=prior.cases[k].markers,n=images[k+'_m'].warps/170;
    let total=0,block=0,lost=0,mass=0,peak=0,common=0;
    assert.equal(v.length,8);
    for(const [i,x] of v.entries()){
       const a=x.counts_ns;
       assert.equal(a.length,1+n);assert(a.every(z=>Number.isSafeInteger(z)&&z>=0));
       assert.equal(sum(a),m[i][1]*170);assert.equal(sum(a)-a[0],m[i][2]);
       assert(x.block_ns>x.entry_ns+x.exit_ns&&x.whole_block_sm_ns<=m[i][2]);
       assert(x.whole_block_sm_ns>=a.at(-1));
       total+=sum(a);peak+=a[n];block+=x.block_ns;lost+=x.entry_ns+x.exit_ns;
       common+=x.whole_block_sm_ns;mass+=sum(a.map((z,j)=>z*j));
    }
    output[k]=[100-100*lost/block,100*common/total,100*peak/total,100*mass/(n*total),8*70093866270720*170*n/(1000*mass)];
 }
 return output
}
if(require.main===module){
 if(process.argv[2]==='--fixtures'){
    const examples=JSON.parse(fs.readFileSync(0));
    for(const [v,n,t,want] of examples)assert.deepEqual(histogram(v,n,t),want);
    console.log('Histogram fixtures',examples.length)
 }else{
    const x=JSON.parse(raw('block_edges'));
    assert.equal(x.source,sha(JSON.stringify(JSON.parse(raw('warp_cycles')))));
    assert.equal(x.pass_3352,null);
    if(process.argv[2])assert.deepEqual(derive(process.argv[2]),x.cases);
    console.log(analyze(x.cases))
 }
}
module.exports={group,histogram,derive,analyze};

