'use strict';
// Independent reconstruction of the balanced row-producer test.
// The only required inputs are a plan and the two clocks of each batch.
const fs=require('node:fs'),path=require('node:path'),gz=require('node:zlib'),assert=require('node:assert/strict');
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const read=f=>fs.readFileSync(path.join(__dirname,f)),json=f=>JSON.parse(read(f+'.json'));
const seq=n=>Array.from({length:n},(_,i)=>i);
const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
 Object.fromEntries(Object.entries(v).sort(([x],[y])=>x<y?-1:x>y?1:0)):v);
const base='w05',real=t=>t==='same'?base:t;
const tags=[base,'old',...seq(16).filter(v=>v!==1).map(v=>'w'+Math.floor(v/4)+(4+v%4)),'same'];
const n=tags.length,mac=2720*160*256*65536;
const positive=x=>Number.isSafeInteger(x)&&x>0;
function order(){
 const forward=seq(4).map(index=>{
    const key=t=>hash(JSON.stringify(['extra/v1',index,t]));
    const a=[...tags].sort((x,y)=>key(x)<key(y)?-1:1);
    // Alternately add 1, subtract 2, add 3, ... around a cyclic alphabet.
    return seq(n).map(k=>seq(n).map(pos=>{
       if(pos)k=(k+(pos%2?pos:-pos)+n)%n;
       return a[k];
    }));
 });
 const result=[];
 for(const side of [0,1])for(const p of seq(4)){
    const index=side?3-p:p,out=[],pairs=new Set(),loc=new Set();
    for(const block of seq(n)){
       const line=side?forward[index][n-1-block].slice().reverse():forward[index][block];
       const physical=[...Array(5).fill(line[0]),...line];
       for(let j=0;j<physical.length;j++){
          const tag=physical[j],position=j-5,previous=physical[j===0?0:j-1];
          out.push({tag,position,index,block,side,previous,arm:real(tag)});
          if(j>=5){pairs.add(previous+'/'+tag);loc.add(position+'/'+tag)}
       }
    }
    assert.equal(pairs.size,n*n);
    assert.equal(loc.size,n*n);
    result.push(out)
 }
 return result
}
const design=order(),plan=json('extra_plan');
const id=hash(canonical(plan));
assert.equal(plan.version,1);assert.equal(plan.margin_pct,0.5);assert.equal(plan.pool_th,null);
assert.equal(plan.schedule,hash(canonical(design)));assert.equal(plan.control,base);
assert.equal(plan.launches,13248);assert.equal(plan.scored_per_label,576);
assert.equal(plan.sections,8);assert.equal(plan.matrix_mac,mac);
assert.deepEqual(plan.labels,tags);assert.deepEqual(plan.eligible,tags.slice(0,-1));
for(const [f,v] of Object.entries(plan.all_sources)){
 assert(/^[A-Za-z0-9_]+\.(json|py)$/.test(f));assert.equal(hash(read(f)),v,f)
}
// Cross-check the static assignment by mapping each fragment back to its
// producer and by assigning each output coordinate to exactly one warp.
function checkOwnership(doc){
 assert.deepEqual(doc.kept,plan.eligible);assert.equal(doc.device_run,false);
 assert.equal(Object.keys(doc.arms).length,34);assert.equal(Object.keys(doc.layouts).length,16);
 const ids=new Set(),graphs=new Set();
 for(const tag of doc.kept){
    const program=doc.arms[tag];
    assert.deepEqual([program.sites.IMMA,program.nt,program.registers,program.smem,
      program.stack,program.stores,program.loads],[480,256,255,96272,0,0,0]);
    ids.add(program.text_sha256);
    if(tag==='old')continue;
    const pair=tag.slice(1).split('').map(Number);
    const owner=seq(26).map(slot=>{
       if(slot<10){
          const y=+(slot>=5),x=slot%5;
          return [slot,x===4?[pair[y],3]:[y*4+x,0]]
       }
       const v=slot-10;
       return [slot,[(v>>2)+((v&2)<<1),1+(v&1)]]
    });
    const messages=[],requests=[],seen=new Set();
    for(const w of seq(8)){
       const r=w>>2,c=w&3;
       const a=[c,...seq(5).filter(k=>c!==k)].map(k=>5*r+k);
       const b=(r?[2,3,0,1]:[0,1,2,3]).map(k=>4*c+k);
       for(const k of [...a,...b.map(j=>j+10)]){
          const [sender,sub]=owner[k][1];
          if(sender!==w)requests.push([sender,w,k,sub])
       }
       for(const i of a)for(const j of b)for(const s of [0,1]){
          const v=j*2+s;
          assert.equal(w,Math.floor(i/5)*4+Math.floor(v/8));
          seen.add(i*32+v);messages.push([w,i,v]);
       }
    }
    assert.equal(seen.size,320);assert.equal(requests.length,46);
    const d=doc.layouts[tag];
    assert.deepEqual(d,{writes:26,extra:pair,external_reads:46,mma:320,communication:hash(canonical(requests)),
       producers:hash(canonical(owner)),output_map:hash(canonical(messages))});
    graphs.add(d.communication)
 }
 assert.equal(graphs.size,16);assert.equal(ids.size,17);
}
checkOwnership(json('extra_build'));
function inspect(doc){
 assert.deepEqual(Object.keys(doc).sort(),['max_gap_ns','plan','pool_th','series']);
 assert.equal(doc.plan,id);assert.equal(doc.pool_th,null);assert(positive(doc.max_gap_ns));
 assert.equal(doc.series.length,8);
 const group=Object.fromEntries(tags.map(t=>[t,[]]));
 let scored=0;
 for(const [k,part] of doc.series.entries()){
    assert.equal(part.length,n*(n+5));
    part.forEach((q,j)=>{
       assert(Array.isArray(q)&&q.length===2);
       const [w,e]=q;
       assert(positive(w)&&positive(e)&&w<1e9&&e<8e8&&e*999-2000000<=(w+1000000)*1000);
       const z=design[k][j];
       group[z.tag].push({...z,time:q});
       if(z.position>=0)scored+=4;
    })
 }
 const stats={};
 for(const tag of tags){
    const calc=c=>{
       function get(t,pred){
          let count=0,duration=0;
          for(const row of group[t])if(pred(row)){duration+=row.time[c];count++}
          assert(count>0&&Number.isSafeInteger(duration));return {count,duration}
       }
       function compare(pred){
          const a=get(base,pred),b=get(tag,pred);
          assert.equal(a.count,b.count);
          return {n:b.count,tmac_s:b.count*4*mac/(1000*b.duration),
             gain_pct:(a.duration-b.duration)*100/b.duration}
       }
       const by=(field,keys)=>keys.map(v=>compare(r=>r.position>=0&&r[field]===v).gain_pct);
       const overall=compare(r=>r.position>=0);
       assert.equal(overall.n,144);
       return {...overall,inputs:by('index',seq(4)),sides:by('side',[0,1]),preceding:by('previous',tags),
         positions:by('position',seq(n)),full:compare(()=>true).gain_pct}
    };
    stats[tag]={wall:calc(0),event:calc(1)};
 }
 const bulk=t=>Object.values(stats[t]).flatMap(r=>[r.gain_pct,r.full,...r.sides,...r.inputs]);
 const floor=Math.max(.5,...bulk('same').map(Math.abs));
 const ok=q=>q.filter(x=>x>0).length>=14;
 const retest=tags.slice(2,-1).filter(t=>doc.max_gap_ns<=1e9&&bulk(t).every(x=>x>floor)&&
    Object.values(stats[t]).every(r=>ok(r.preceding)&&ok(r.positions)));
 retest.sort((x,y)=>stats[y].wall.gain_pct-stats[x].wall.gain_pct||(x<y?-1:1));
 assert.equal(scored,10368);
 return {launches:13248,per_label:576,scored,stats,minimum_pct:floor,retest,pool_th:null};
}
function selfTest(){
 const make=(boost,placebo=0)=>({plan:id,max_gap_ns:500000000,pool_th:null,series:design.map(sec=>sec.map(r=>{
    const w=100000000-(r.tag==='w04'?boost:r.tag==='same'?placebo:0);
    return [w,w-20000]
 }))});
 const zero=make(0);assert.deepEqual(inspect(zero).retest,[]);
 const pass=make(1500000);assert.deepEqual(inspect(pass).retest,['w04']);
 assert.deepEqual(inspect(make(1500000,2000000)).retest,[]);
 assert.deepEqual(inspect({...pass,max_gap_ns:1000000001}).retest,[]);
 const oneSide=make(1500000);oneSide.series.splice(4,4,...zero.series.slice(4));
 assert.deepEqual(inspect(oneSide).retest,[]);
 for(const key of ['position','previous']){
   const v=make(20000000),values=key==='position'?seq(5):tags.slice(0,5);
   for(const [k,row] of design.entries())for(const [j,q] of row.entries()){
      if(q.tag==='w04'&&q.position>=0&&values.includes(q[key]))v.series[k][j]=zero.series[k][j];
   }
   const x=inspect(v);
   assert(x.stats.w04.wall.gain_pct>5);assert.deepEqual(x.retest,[]);
 }
 for(const mutate of [x=>x.plan='x',x=>x.series.pop(),x=>x.series[2].pop(),
    x=>x.series[0][5][0]=123,x=>x.pool_th=400,x=>x.max_gap_ns=true]){
    const z=structuredClone(pass);mutate(z);assert.throws(()=>inspect(z))
 }
 console.log('Row balance: schedule, placebo, gap, 5/18 exceptions, 6 invalid documents rejected')
}
if(require.main===module){
 if(process.argv[2]==='--self-test')selfTest();
 else {
  const doc=json('extra_summary'),q=inspect(doc);
  if(process.argv[2]){
    const file=k=>fs.readFileSync(path.join(process.argv[2],k));
    const d=JSON.parse(gz.gunzipSync(file('samples.json.gz'))),p=JSON.parse(file('result.json'));
    assert(d.complete&&d.final_check&&d.after_release);assert.equal(d.binding,id);
    assert.equal(d.rows.length,3312);
    const rowplan=design.flat(),pairs=doc.series.flat();
    for(const [k,r] of d.rows.entries()){
       for(const [f,v] of Object.entries(rowplan[k]))assert.equal(r[f],v);
       assert.equal(r.count,4);assert.equal(r.end-r.begin,r.wall_ns);
       assert.deepEqual(pairs[k],[r.wall_ns,r.event_ns]);
    }
    assert.equal(doc.max_gap_ns,p.telemetry.max_gap_ns);
    assert.deepEqual(q,p.measurements);
  }
  console.log({launches:q.launches,scored:q.scored,margin:q.minimum_pct,
    control:q.stats.w05.wall.tmac_s,retest:q.retest});
 }
}
module.exports={inspect};

