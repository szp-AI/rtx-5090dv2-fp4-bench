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


const numeric=require(root+'r101/verify101.cjs'),trial=require(root+'r101/check101.cjs');
const {identity}=require(root+'r124/check124.cjs');
const words=510*8192;
function supplementary(){
 const vectors=JSON.parse(read(root+'r125/vectors125.json'));
 const arms=numeric.q.arms;
 const programs=['s04','s08','s16','s32','alt8','grp8'];
 const order=vectors.inputs.flatMap(({k,hashes},i)=>{
    same(k,i);
    return programs.map((t,j)=>['partial',i,j,t,arms[t].grid,arms[t].nt,32768,hashes[3]]);
 });
 same(order.length,24);
 return {order,inputs:vectors.inputs.map(row=>row.hashes.slice(0,2)),anchors:hash(vectors),arms,words,speed_credit:0};
}
const q=supplementary();
function checkRows(d){
 const rows=d.rows;
 same(rows.length,24);
 numeric.capacity(d.device_capacity);
 same(d.input_readback,q.inputs.flat());
 let prior=0;
 for(let [j,r] of rows.entries()){
    fields(r,'phase index side tag count include_start begin_ns end_ns checked_ns event_ns wall_ns words errors boundaries grid nt rounds result');
    for(let k in r)if(!['phase','tag','result','boundaries'].includes(k))ok(nat(r[k]));
    same([r.phase,r.index,r.side,r.tag,r.grid,r.nt,r.rounds,r.result],q.order[j]);
    same([r.count,r.words,r.boundaries,r.errors],[1,words,true,0]);
    const {include_start:a,begin_ns:b,end_ns:e,checked_ns:t}=r;
    ok(prior<a&&a<b&&b<e&&e<t&&a<1e11&&e-b===r.wall_ns&&r.wall_ns<14e8&&r.event_ns>0&&r.event_ns<12e8);
    prior=t;
 }
}
function assess(d,j){
 fields(d,'plan code complete device_capacity rows input_readback samples checkpoints end_ns rechecks seen final_check after_release paired_queries client_checks');
 same([d.complete,d.plan,d.code],[true,hash(q),numeric.code]);
 checkRows(d);
 const m=d.samples;
 const {auditMeter}=require(root+'r61/independent.cjs'),{active,monitor}=auditMeter(d,['partial']);
 const clients=m.flatMap((v,i)=>(v.retry_bad?[0,1,1,0]:[0,1]).map(x=>[i,x]));
 same(d.client_checks,clients);
 ok(m.every(r=>r.W>0)&&d.rechecks.every(v=>v[3].W>0&&v[4].W>0));
 const l=m.findLastIndex(x=>x.sample_ns<=d.rows[0].include_start),r=m.findIndex(x=>x.start_ns>=d.rows.at(-1).checked_ns);
 const gap=Math.max(...m.slice(13,-1).map((x,i)=>x.e1_ns-m[12+i].e0_ns));
 ok(gap<=1e9);
 const coverage={...monitor,active,samples:m.length,checkpoints:d.checkpoints.length,bracket:[l,r],
    bracket_W:2e6*(m[r].delta_mJ-m[l].delta_mJ)/(m[r].e0_ns+m[r].e1_ns-m[l].e0_ns-m[l].e1_ns),
    max_gap_ns:Math.max(...m.slice(1).map((x,i)=>x.start_ns-m[i].start_ns)),power_certified:false,rechecks:d.rechecks.length};
 near({results:24,words:24*words,monitor:coverage,dual:paired(d),pairs:clients.length/2,internal_gap:gap,throughput:null},j);
}
function cross(dir,report,fixture=null){
 const test=fixture!==null;
 if(test){same(dir,null);same(fixture.kind,'CPU fixture only')}
 const required=['parents130.py','plan130.py','core130.py','review130.py','session130.py'];
 const acquisition=Object.fromEntries(required.map(f=>[f,sha(read(f))]));
 const previous={};
 let prim,caps;
 same(Object.keys(report).sort(),['basis','partial','trial']);
 for(const [k,n,results] of [['basis',90,717],['partial',8,24],['trial',18,2232]]){
    const [a,b]=test?fixture.stages[k].map(x=>Buffer.from(x,'base64')):['.json.gz','.evidence.json.gz'].map(s=>fs.readFileSync(path.join(dir,k+s)));
    const d=JSON.parse(z.gunzipSync(a)),m=JSON.parse(z.gunzipSync(b));
    if(test){same(d.fixture,true);delete d.fixture}
    if(k==='basis'){caps=d.device_capacity;prim=a;numeric.assess(a,report[k].policy,test)}
    if(k==='partial')assess(d,report[k].policy);
    if(k==='trial'){same(d.validation,prim.toString('base64'));trial.assess(a,report[k].policy,test)}
    same(caps,d.device_capacity);
    const transfers={loaded:n,returned:n,inputs_after:n,seeded:results,kept:0,starts:0,c_after:0,results};
    same(m,{stage:k,acquisition,previous,payload:sha(a),transfers,board:m.board});
    same(report[k].transfers,transfers);
    same(report[k].board,identity(m.board,d));
    previous[k]=[sha(a),sha(b)];
 }
 return previous;
}
function exercise(x){
 same(x.kind,'CPU test only');
 const d=x.doc;same(d.fixture,true);delete d.fixture;
 assess(d,x.counts);
 let failures=0;
 for(const row of d.rows){
    for(const [k,v] of Object.entries({index:-1,rounds:1,nt:0,grid:0,phase:'draw',result:'',boundaries:1,tag:'q0',words:0,side:6})){
        const orig=row[k];row[k]=v;
        ok.throws(()=>checkRows(d));failures++;row[k]=orig;
    }
 }
 same(failures,240);assess(d,x.counts);
 console.log('R130 CPU rows, rejected',failures);
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(!args.length)console.log('supplement',hash(q),q.order.length);
 else if(args[0]==='--joined'&&args.length===1){
   const x=JSON.parse(fs.readFileSync(0));
   cross(null,x.checks,x);
   x.stages.partial[1]=x.stages.basis[1];
   ok.throws(()=>cross(null,x.checks,x));console.log('R130 synthetic triple checked');
 }
 else if(args[0]==='--pipe'&&args.length===1)exercise(JSON.parse(fs.readFileSync(0)));
 else {same([args[0],args.length],['--records',2]);console.log(cross(args[1],JSON.parse(fs.readFileSync(0))))}
}
module.exports={cross,assess};
