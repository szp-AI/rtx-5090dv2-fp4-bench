'use strict';
// Independent wall-cost replay. Walk each scheduled row at all cyclic offsets
// of one width, then add the two cost ledgers. All quantities are integers.
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const z=require('node:zlib'),crypto=require('node:crypto');
const read=(...s)=>fs.readFileSync(path.join(...s));
const lib=fs.existsSync(path.join(__dirname,'six_dual.cjs'))?__dirname:path.join(__dirname,'../public');
const h=x=>crypto.createHash('sha256').update(x).digest('hex');
const NS=1e9,Q='65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30';
const GROUPS=[
 [67,4,'measure',48,'35ebd7a4f6e5d70b3b4f6f292cfc4dac636a6ba715f2c2e070b3563564e21472'],
 [69,4,'measure',36,'c5070579003dc598500797bfd663a834684c9e6c88465cea21f189850cdddd13'],
 [72,1,'score',42,'e36838ac4985b4d6256f86c709b4f7b62946cf55cc08944c8175ad8bceaaa805'],
 [78,1,'plain',480,'0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31']
];
function trace(dir,[num,width,phase,n,sha256]){
 const folder=path.join(dir,'r'+num),raw=read(folder,'capture'+num+'.json.gz');
 a.equal(h(raw),sha256);
 const src=JSON.parse(z.gunzipSync(raw));
 if(num===78)a.equal(src.plan,'a3515fed23d1b6fca87d856360d76028964ab8004d10a7b62ae662e9f282426e');
 else a.equal(JSON.parse(read(folder,'images'+num+'.json')).images.q0.image,Q);
 a(src.complete && src.final_check && src.after_release);a.equal(src.device_capacity.q0,3);
 a(src.samples.length>0 && src.samples.every(x=>x.limit===400&&x.enforced===400&&x.C<63&&(x.flags&232)===0));
 const base=src.rows.filter(r=>r.tag==='q0');
 a(base.every(r=>!r.errors&&(r.guard||r.boundaries)&&r.words===4177920*width&&r.end_ns-r.begin_ns===r.wall_ns));
 const lengths=r=>r.checked_ns-r.include_start,main=base.filter(r=>r.phase===phase);
 const short=base.filter(r=>r.phase==='layout');a.equal(short.length,1);a.equal(main.length,n);
 const short_ns=lengths(short[0]),cost=main.map(lengths);
 return {width,cost,short_ns,doc:{sha256,n,batch_ns:cost.reduce((x,y)=>x+y),short_ns,
     compute_ns:main.reduce((x,r)=>x+r.wall_ns,0)}};
}
function frames(mode){
 const {seq,plan}=require(path.join(lib,mode+'_dual.cjs')).build();
 a.equal(plan.max_seconds,175);a.equal(plan.arms.q0.image,Q);
 const sections=[[0,seq.length-1,173-12],[0,seq.length,175-12]];
 for(let i=0;i<seq.length;i+=512)sections.push([i,Math.min(i+512,seq.length),100]);
 function count(a,width){return a.filter(r=>r[1]>0&&r[4]===width).length}
 function span(first,stop,width){return [count(seq.slice(0,first),width),count(seq.slice(0,stop),width)]}
 const bounds=sections.map(([first,stop,cap_s])=>{
   const part=seq.slice(first,stop);
   return {first,stop,cap_s,single:span(first,stop,1),quad:span(first,stop,4),
     short:part.filter(x=>x[0]==='layout').length,
     changed:part.reduce((t,[phase,,,name,n])=>t+((phase!=='layout'&&!name.startsWith('q0'))?n:0),0)};
 });
 return {seq,bounds}
}
function rotate({seq,bounds},{width,cost,short_ns}){
 return cost.map((_,i)=>{
   const totals=Array(bounds.length).fill(0);
   for(const [k,[kind,,,,n]] of seq.entries()){
     if(n!==width)continue;
     const ns=kind==='layout'?short_ns:cost[i++%cost.length];
     if(k+1<seq.length)totals[0]+=ns;
     totals[1]+=ns;totals[2+Math.floor(k/512)]+=ns;
   }
   return totals;
 });
}
function range(){return [Number.MAX_SAFE_INTEGER,Number.MIN_SAFE_INTEGER]}
function add(dst,c){
 a(Number.isSafeInteger(c));dst[0]=Math.min(c,dst[0]);dst[1]=Math.max(c,dst[1])
}
function pair(bounds,quads,ones){
 const result={cases:0,baseline_inside:0,slack_ns:bounds.map(range),
   delay_ns:[range(),range()],limiter_indices:range(),with_3s:[0,0,0,0,0]};
 for(const u of ones)for(const t of quads){
    result.cases++;
    const avail=bounds.map((s,k)=>s.cap_s*NS-t[k]-u[k]);
    if(Math.min(...avail)>0)result.baseline_inside++;
    avail.forEach((v,i)=>add(result.slack_ns[i],v));
    for(const j of [1,0]){
       const budget=j*3*NS;
       const steps=avail.map((v,k)=>Math.ceil((v-budget)/bounds[k].changed)-1);
       const limit=Math.min(...steps);
       add(result.delay_ns[j],limit);
       if(j){
          add(result.limiter_indices,steps.indexOf(limit));
          result.with_3s.forEach((_,i)=>{
             const ok=bounds.every((b,k)=>avail[k]>budget+b.changed*1000000*i);
             a.equal(ok,i*1000000<=limit);
             if(ok)result.with_3s[i]++;
          });
       }
    }
 }
 return result;
}
function verify(dir,target){
 const q={schema:'historical-cost-1',device_result:null,references:{},tests:{}},traces={};
 for(const spec of GROUPS){
    let t=trace(dir,spec);traces[spec[0]]=t;q.references[spec[0]]=t.doc;
 }
 let count=0;
 for(const mode of ['six','mosaic']){
    const f=frames(mode),pairs={},blocks={};
    for(const n in traces)blocks[n]=rotate(f,traces[n]);
    for(const m of [67,69])for(const s of [72,78]){
       const r=pair(f.bounds,blocks[m],blocks[s]);pairs[m+'-'+s]=r;count+=r.cases;
    }
    q.tests[mode]={bounds:f.bounds,pairs};
 }
 a.deepEqual(q,target);
 for(const mode of ['six','mosaic'])for(const field of ['cap_s','stop','changed','short','first']){
    const fake=structuredClone(target);fake.tests[mode].bounds[0][field]+=1;a.throws(()=>a.deepEqual(fake,q));
 }
 console.log(count,'historical cost combinations, 10 altered ceilings or bounds rejected');
}
if(require.main===module)verify(process.argv[2],JSON.parse(read(__dirname,'fp_margin.json')));
module.exports={trace,frames,pair,verify};
