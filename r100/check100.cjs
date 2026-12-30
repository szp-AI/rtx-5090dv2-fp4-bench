'use strict';
const path=require('node:path'),fs=require('node:fs'),z=require('node:zlib'),c=require('node:crypto'),ok=require('node:assert/strict');
const eq=ok.deepStrictEqual,sha=b=>c.createHash('sha256').update(b).digest('hex');
const root=fs.existsSync(path.join(__dirname,'../r75'))?'../r75/':'../release/r75/';
const read=k=>fs.readFileSync(path.join(__dirname,k)),N=8160;
const range=n=>Array.from({length:n},(_,i)=>i),sort=a=>a.sort((u,v)=>u-v);
function ordered(r){
 const w=r.warps,d=r.markers,p=N/w;
 ok(w===2||w===4);eq(d.size,p+N*32);
 const raw=z.inflateSync(Buffer.from(d.data,'base64'),{maxOutputLength:d.size});
 eq(raw.length,d.size);eq(sha(raw),d.sha);
 const units=range(170).map(()=>[]),E=[[],[]];
 function u32(i,k){
    const pos=p+i+N*k*4;
    return raw[pos]+256*raw[pos+N]+65536*raw[pos+2*N]+16777216*raw[pos+3*N];
 }
 for(let i=0;i<N;i++){
    const id=raw[Math.floor(i/w)];ok(id<170);
    const row=range(8).map(k=>u32(i,k));
    for(let k of [0,4])ok(row[k]<=row[k+1]&&row[k+1]<row[k+2]&&row[k+2]<=row[k+3]);
    units[id].push(row);
    E[0].push(row[2]);E[1].push(row[3]);
 }
 E.forEach(sort);eq(E[1].at(-1),d.span_ns);
 const sizes=units.map(x=>x.length),len=Math.min(...sizes);
 ok(len>=20);
 let cycleMin=Infinity,cycleMax=-1,candidates=0;
 let bands=range(4).map((k)=>range(len).map(()=>k%2?-1:Infinity)),bins=new Map();
 for(let u of units){
    const n=u.length;bins.set(n,1+(bins.get(n)||0));
    const stop=Math.min(...u.map(t=>t[3]));
    for(let row of u){
       if(row[2]>stop)continue;
       candidates++;cycleMin=Math.min(cycleMin,row[6]-row[5]);cycleMax=Math.max(cycleMax,row[7]-row[4]);
    }
    for(let k=0;k<4;k++){
       const v=sort(u.map(x=>x[k])),pick=k%2?Math.max:Math.min;
       v.length=len;
       bands[k]=bands[k].map((x,j)=>pick(x,v[j]));
    }
 }
 eq(bands[0][0],0);
 return {allocation:[...bins.entries()].sort(([a],[b])=>a-b),cycles:[cycleMin,cycleMax],candidates,
      first:[bands[2][0],bands[3][0]],starts:bands.slice(0,2),exits:bands.slice(2,4),global_exits:E};
}
function runs(v){
 let out=[];
 for(let j=0;j<v.length;j++){
    if(v[j]<=0)continue;
    let a=j,m=v[j],t=j;
    while(j+1<v.length&&v[j+1]>0){
       if(v[++j]<m){m=v[j];t=j}
    }
    out.push([a+1,j+1,m,t+1,Math.ceil(m/4)-1]);
 }
 return out;
}
function scope(observed,compare){
 const x={count:compare.length,cycles_margin:observed.cycles[0]-Math.max(...compare.map(t=>t.cycles[1]))};
 for(let k of ['starts','exits','global_exits']){
    const vals=observed[k][0],count=Math.min(vals.length,...compare.map(t=>t[k][1].length)),bounds=[];
    const v=range(count).map(j=>{
       let mx=-1;
       for(let peer of compare)mx=Math.max(mx,peer[k][1][j]);
       if(k==='exits')bounds.push([vals[j],mx]);
       return vals[j]-mx;
    });
    x[k]={rank_count:count,positive:runs(v),full_sha256:sha(JSON.stringify(v))};
    if(k==='exits')x[k].bounds=bounds;
 }
 return x;
}
function check(){
 const seal=read(root+'SHA256SUMS');
 eq(sha(seal),'4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821');
 for(let line of seal.toString().trim().split('\n')){
    const [h,n]=line.split('  ');eq(path.basename(n),n);eq(sha(read(root+n)),h);
 }
 const b=require(root+'archive75.cjs').run(),source=sha(b);
 eq(source,'820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad');
 const d=JSON.parse(z.gunzipSync(b)),rows=d.rows;
 eq(rows.length,600);eq(d.complete,true);
 const ids=range(rows.length-24).map(x=>x+24);
 let focus=ids.reduce((a,b)=>rows[a].wall_ns<rows[b].wall_ns?b:a);
 eq([focus,rows[focus].tag,rows[focus].index],[305,'t2',3]);
 const marks=new Map();
 for(let i of ids){
    const t=rows[i];eq([t.phase,t.words,t.errors,t.boundaries,t.end_ns-t.begin_ns],['measure',16711680,0,true,t.wall_ns]);
    if(['t2','b2','t4','b4'].includes(t.tag))marks.set(i,ordered(t));
 }
 const matches=[],by={same:[],input:[],setting:[],all:[]},controls={};
 for(let [i,m] of marks){
    const r=rows[i],same=r.index===3,t=r.tag==='t2';
    if(i!==focus){
       if(same&&t)by.same.push(m);if(same)by.input.push(m);if(t)by.setting.push(m);by.all.push(m);
    }
    if(!same||!t)continue;
    const {cycles,first,candidates,allocation}=m;
    let a=r.begin_ns,b=r.end_ns,lo=Infinity,hi=Infinity,x=0;
    for(let v of d.samples){
       eq([v.enforced,v.limit],[400,400]);
       if(v.sample_ns<=a)lo=Math.min(lo,a-v.sample_ns);
       else if(v.start_ns>=b)hi=Math.min(hi,v.start_ns-b);
       else x++;
    }
    matches.push({row:i,side:r.side,position:r.pos,wall_ns:r.wall_ns,event_ns:r.event_ns,cycles,first,candidates,allocation,
         first12_end_ns:m.starts[1][11],thirteenth_start_ns:m.starts[0][12],power_overlaps:x,
         gpu_query_overlaps:d.paired_queries.filter(t=>t[5]>a&&t[2]<b).length,power_separation_ns:[lo,hi]});
 }
 eq(matches.length,8);eq(marks.size,192);
 for(let tag of ['u2','s2','t2','b2']){
    const v=ids.filter(i=>rows[i].tag===tag&&rows[i].index===3);eq(v.length,8);
    controls[tag]={wall_ns:v.map(i=>[i,rows[i].wall_ns]),event_ns:v.map(i=>rows[i].event_ns),slow:v.filter(i=>rows[i].wall_ns>127000000).length};
 }
 const doc={source,focus,tag:'t2',index:3,labelled:marks.size,warps:marks.size*N,same:matches,controls,
    scope:Object.fromEntries(Object.entries(by).map(([k,v])=>[k,scope(marks.get(focus),v)])),
    causal:false,new_device_result:false,synchronous_counters:false};
 eq(doc,JSON.parse(read('early100.json')));
 console.log('R100 grid-wide conservative prefix',doc.scope.same.global_exits.positive[0],doc.scope.same.cycles_margin);
}
if(require.main===module)check();
module.exports={runs,scope,ordered};
