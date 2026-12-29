// R78 read-only replay. Match the same slot in both collection conditions.
'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const crypto=require('node:crypto'),eq=require('node:assert/strict');
const capture='0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31';
const plan='a3515fed23d1b6fca87d856360d76028964ab8004d10a7b62ae662e9f282426e';
const clocks=['wall_ns','inside_ns','event_ns'],ops=65536*128*2*510*128*64;
const tags=['q0','free','level','half'];
const latin=['ABDC','BCAD','CDBA','DACB'];
const inputs=['qflh','qfhl','qlfh','qlhf','qhfl','qhlf'];
const columns=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum',
               'smsp__warps_eligible.sum','smsp__warps_active.sum'];
function load(dir) {
  const gz=fs.readFileSync(path.join(dir,'capture78.json.gz'));
  eq.equal(crypto.createHash('sha256').update(gz).digest('hex'),capture);
  return JSON.parse(z.gunzipSync(gz));
}
function aggregate(rows) {
  const out={n:rows.length};
  eq(rows.length>0);
  for(const key of clocks){
    const v=rows.map(r=>r[key]);
    out[key]=[Math.min(...v),Math.max(...v),v.reduce((s,x)=>s+x,0)];
  }
  if(rows[0].counts){
    out.sums={};
    for(const [j,key] of Array.from('EATRW').entries()){
      const total=rows.reduce((s,r)=>s+BigInt(r.counts[j]),0n);
      eq(total<=BigInt(Number.MAX_SAFE_INTEGER));
      out.sums[key]=Number(total);
    }
    const ratios=rows.map(r=>Number(1000000n*BigInt(r.counts[1])/BigInt(r.counts[0])));
    out.AE_ppm=[Math.min(...ratios),Math.max(...ratios)];
  }
  return out;
}
function replay(doc){
  eq.equal(doc.plan,plan); eq.equal(doc.complete,true); eq.equal(doc.seen,true);
  eq.equal(doc.verified_inputs,18); eq.deepEqual(doc.capacity,{free:6,half:3,level:6,q0:3});
  const rows=doc.rows;
  eq.equal(rows.length,2316); eq.equal(doc.groups.length,48);
  for(const [i,r] of rows.entries()){
    eq.equal(r.words,4177920);eq.equal(r.errors,0);eq.equal(r.boundaries,true);
    eq.equal(r.shared,[0,0,14336,29696][tags.indexOf(r.tag)]);
    eq(r.include_start>(i?rows[i-1].checked_ns:0)&&r.begin_ns>=r.include_start&&r.submit_ns>=r.begin_ns);
    eq(r.checked_ns>r.end_ns&&r.end_ns>r.submit_ns);
    eq.equal(r.end_ns-r.begin_ns,r.wall_ns);eq.equal(r.end_ns-r.submit_ns,r.inside_ns);
    eq(clocks.every(k=>Number.isSafeInteger(r[k])&&r[k]>0));
    if(i<12)eq.deepEqual([r.index,r.slot,r.phase,r.tag],[i>>2,i%4,i<4?'layout':'warm',tags[i%4]]);
  }
  const batches=Object.fromEntries(tags.map(k=>[k,[]])),hist={all:{},off:{}};
  for(let d=0;d<16;d++){hist.all[d]=Array(6).fill(0);hist.off[d]=Array(4).fill(0)}
  const plain=[[],[]],off=[[],[]],profiled=[[],[]];
  let count=0;
  for(let turn=0;turn<4;turn++)for(let item=0;item<6;item++){
    const input=item+3,place=(item-turn+6)%6,block=turn*12+place*2;
    const a=block+place%2,b=a===block?block+1:block;
    eq.equal(doc.groups[a],null);
    const m=doc.groups[b];eq(m);eq.equal(m.passes,1);eq.equal(m.manual,true);eq.equal(m.dropped,0);
    eq.deepEqual(m.metrics,columns);for(let k of ['raw','event_ns','planned'])eq.equal(m[k].length,16);
    for(let slot=0;slot<16;slot++){
      const ch=latin[(turn+(slot>>2))%4][slot%4];
      const tag=tags['qflh'.indexOf(inputs[item][ch.charCodeAt(0)-65])];
      const same=[a,a,a,b,b,b].map((g,i)=>rows[12+48*g+16*(i%3)+slot]);
      same.forEach((r,i)=>{
        eq.deepEqual([r.index,r.slot,r.tag,r.phase],[input,slot,tag,i===4?'profiled':'plain']);
      });
      const metric=m.raw[slot],mid=same[4],name='x'+String(slot).padStart(2,'0')+'_'+tag+'_'+input+'_'+slot;
      eq.equal(name,metric.name);eq.equal(name,m.planned[slot]);eq.equal(m.event_ns[slot],mid.event_ns);
      const v=metric.counters;
      eq(v.length===5&&v.every(x=>Number.isSafeInteger(x)&&x>0));
      eq(v[1]<=v[0]&&v[4]>=v[3]); eq.equal(v[2],510*64*65536);
      count++;
      const ordinary=same.filter((_,i)=>i!==4);
      for(const r of ordinary)eq(clocks.every(k=>ops/(1000*r[k])<2311.7824));
      batches[tag].push(...ordinary);
      if(tag!=='half')continue;
      let mixed=0,clean=0;
      for(const [i,r] of ordinary.entries()){
        const slow=Number(r.event_ns>33000000);
        eq(clocks.every(k=>slow?r[k]>33000000:r[k]<33000000));
        plain[slow].push(r);mixed+=slow;
        if(i<3){off[slow].push(r);clean+=slow}
      }
      for(let depth=0;depth<=slot;depth++){hist.all[depth][mixed]++;hist.off[depth][clean]++}
      const late=Number(mid.wall_ns>35000000);
      eq(clocks.every(k=>late?mid[k]>35000000:mid[k]<35000000));
      eq.equal(late,Number(v[1]*10<v[0]*9));
      profiled[late].push({...mid,counts:v});
    }
  }
  eq.equal(count,384);
  return {capture,plan,ops,arms:Object.fromEntries(tags.map(k=>[k,aggregate(batches[k])])),
     plain:plain.map(aggregate),off:off.map(aggregate),profiled:profiled.map(aggregate),history:hist,qualification:null};
}
module.exports={load,replay};
if(require.main===module){
  const actual=replay(load(process.argv[2]));
  const expected=JSON.parse(fs.readFileSync(path.join(__dirname,'capacity_ranges.json'),'utf8'));
  eq.deepEqual(actual,expected);
  console.log('R78 independent replay OK',actual.plain.map(r=>r.n),actual.profiled.map(r=>r.n));
}
