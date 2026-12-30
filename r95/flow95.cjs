'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),ok=require('node:assert/strict');
const {layout,arms,hash,ledger}=require('./check95.cjs');
const sha=v=>require('node:crypto').createHash('sha256').update(v).digest('hex');
const read=k=>fs.readFileSync(path.resolve(__dirname,k));
const doc=k=>JSON.parse(k.endsWith('gz')?z.gunzipSync(read(k)):read(k));
const eq=ok.deepEqual,range=n=>Array.from({length:n},(_,i)=>i),unique=v=>[...new Set(v)],sum=v=>v.reduce((a,b)=>a+b,0);
function cmp(a,b){
  for(let i=0;i<Math.min(a.length,b.length);i++){
    const d=Array.isArray(a[i])?cmp(a[i],b[i]):a[i]-b[i];
    if(d)return d;
  }
  return a.length-b.length;
}
function sections(records){
  return unique(records.map(t=>t[0])).map(p=>{
     const cells=records.filter(t=>t[0]===p);
     const degrees=k=>unique(cells.map(t=>t[k])).map(u=>cells.filter(t=>t[k]===u).length).sort((a,b)=>b-a);
     const rows=degrees(1),cols=degrees(2);
     eq(cols,range(rows[0]).map(j=>rows.filter(n=>n>j).length));
     return [rows,cols];
  }).sort(cmp);
}
const profiles=Object.fromEntries(arms.map(k=>[k,layout(k).map(v=>hash(sections(v)))]));
function analyze(k,s,loop,n,unroll){
  const w=range(n),reg=x=>{
    const match=/^R(\d+)(?:\.reuse)?$/.exec(x);
    ok(match&&+match[1]<n);return +match[1];
  };
  const hints=range(6).map(()=>0),trace=[],codes=[],targets=new Set(),used=new Set();
  const moves=[],matrices=[];
  let padding=0;
  eq(s.length,loop.count);eq(loop.end-loop.start,(s.length-1)*16);
  const m='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
  for(let [j,op] of s.entries()){
    if(op.startsWith(m)){
      const items=op.slice(m.length).split(', ');eq(items.splice(6),['URZ','0x0']);
      const r=items.map(reg);
      eq(r.length,6);
      items.forEach((o,i)=>{if(o.includes('.reuse'))hints[i]++});
      targets.add(r[0]);matrices.push(r);trace.push([j,r]);
      for(let i=0;i<6;i++){
         const count=i<4?4:i===4?2:1;
         if(i<4)ok(!(r[i]%4));
         ok(r[i]+count<=n);
         for(let l=0;l<count;l++)used.add(r[i]+l);
      }
    }else if(op.startsWith('MOV ')){
      const r=op.slice(4).split(', ').map(reg);
      eq(r.length,2);moves.push(r);trace.push([j,r]);r.forEach(v=>used.add(v));
    }else if(op==='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ')padding++;
    else codes.push(op);
  }
  eq(matrices.length,unroll*24);eq(loop.mma,matrices.length);eq(loop.pads,padding);
  eq(loop.other,4+moves.length);eq([...targets].sort((a,b)=>a-b),loop.destinations);
  eq(codes.length,4);ok(codes.includes('WARPSYNC.ALL'));
  const [a,b,c]=codes.filter(t=>t!=='WARPSYNC.ALL');
  const [,u,v]=/^IADD R(\d+), R\1, 0x([a-f0-9]+)$/.exec(a);
  eq(parseInt(v,16),unroll);ok(+u<n&&!used.has(+u));
  const [,p,r]=/^ISETP\.NE\.U32\.AND P(\d+), PT, R(\d+), 0x10000, PT$/.exec(b);
  eq(u,r);eq(c,s.at(-1));eq(c,'@P'+p+' BRA 0x'+loop.start.toString(16));
  const edges=new Map(),inputs=[new Map(),new Map()],scales=new Set(),records=[];
  const seq=[],vector=i=>w.slice(i,i+4);
  const slice=(k,h)=>k+':'+h;
  function add(map,k,v){
     if(map.has(k))eq(map.get(k),v);
     map.set(k,v);
  }
  for(let trip=0;trip<2;trip++){
     for(let [pos,z] of trace){
       if(z.length===2){w[z[0]]=w[z[1]];continue;}
       const [d,a,b,c,m,f]=z;
       const x=vector(a),y=vector(b),id=w[f];
       ok([...x,...y,id,w[m]].every(Number.isSafeInteger));eq(w[m+1],id);
       const left=x.join(','),right=y.join(',');
       add(inputs[0],left,w[m]+'/'+id);add(inputs[1],right,id);scales.add(id);
       const key=id+'|'+left+'|'+right;
       if(!edges.has(key)){
          eq(trip,0);const start=vector(c);ok(start.every(Number.isSafeInteger));
          edges.set(key,{start,indices:[],locations:[],step:0,data:null});records.push([id,left,right]);
       }
       const o=edges.get(key);
       if(o.step)eq(vector(c),o.data);
       if(!trip){o.indices.push(seq.length);o.locations.push(pos);seq.push([left,right]);}
       o.step++;
       o.data=range(4).map(i=>slice(key+'/'+o.step,i));
       for(let l=0;l<4;l++)w[d+l]=o.data[l];
     }
     eq(edges.size,24);
     for(let item of edges.values()){
        eq(item.step,unroll*(trip+1));
        eq(item.start.map(r=>w[r]),item.data);
     }
  }
  const shape=sections(records),warps=profiles[k].filter(q=>q===hash(shape)).length;
  ok(warps>0);
  const cells=[...edges.values()];
  const ids=[...inputs.flatMap(t=>[...t.keys()].flatMap(q=>q.split(',').map(Number))),
      ...cells.flatMap(x=>x.start),...[...inputs[0].values()].map(x=>+x.split('/')[0]),...scales];
  eq(unique(ids).length,ids.length);
  function gaps(key,period){
    const all=cells.flatMap(o=>o[key].map((v,i,a)=>(a[i+1]??(period+a[0]))-v));
    eq(sum(all),period*24);return all;
  }
  const intervals=gaps('indices',seq.length),width=gaps('locations',s.length);
  return {shape,warps,distinct_inputs:ids.length-96,ops:seq.length,control:4,padding,moves:moves.length,
      hints,renames:matrices.filter(t=>t[0]!==t[3]).length,
      short:intervals.filter(x=>x<=4).length,under8:intervals.filter(x=>x<8).length,
      gap:Math.min(...intervals),high:Math.max(...intervals),slots:Math.min(...width),
      deviation:sum(intervals.map(x=>(x-24)**2)),adjacent:[0,1].map(i=>seq.filter((pair,j)=>pair[i]===seq[(j+1)%seq.length][i]).length)};
}
function summary(rows){
  const weighted=f=>sum(rows.map(x=>x.warps*f(x)));
  return {min_spacing:Math.min(...rows.map(t=>t.gap)),matrix:weighted(x=>x.ops),extra:weighted(x=>x.moves+x.padding+4),
    distinct_inputs:weighted(x=>x.distinct_inputs),copies:weighted(x=>x.moves),adjacent:[0,1].map(j=>weighted(x=>x.adjacent[j])),
    register_renames:weighted(x=>x.renames),min_slots:Math.min(...rows.map(t=>t.slots)),under8:weighted(x=>x.under8),deviation:weighted(x=>x.deviation)};
}
function run(){
 const raw=[],traces={},selections=doc('selection95.json');
 for(const q of ['','mix-','next-']){
   const table=doc(q+'build95.json'),t=doc(q+'traces95.json.gz');
   for(let [h,v] of Object.entries(t))eq(sha(v.join('\n')),h);
   eq(Object.keys(t).sort(),unique(table.flatMap(r=>r.loop_sha256)).sort());
   raw.push(...table);Object.assign(traces,t);
 }
 const cases=[];
 for(const k of arms)for(const t of ['row','col','wave'])for(const n of [4,8,16,32])
    for(const p of ['plain','split'])for(const o of ['-O1','-O3'])cases.push([k,t,n,p,o]);
 for(let i of range(120))cases.push(['a61','mix'+i,32,'plain','-O1']);
 for(let i of [57,59,69,71])cases.push(['a69','mix'+i,32,'plain','-O1']);
 eq(raw.map(t=>t.case),cases);
 const all=raw.map(r=>{
    const [k,,n,,opt]=r.case;
    eq([r.local,r.loads,r.stores,r.stack],[0,0,0,0]);ok(r.registers>0&&r.registers<=255);
    eq(r.options,['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v','--ptxas-options='+opt,'-no-cache']);
    const m=r.loops.map((v,j)=>analyze(k,traces[r.loop_sha256[j]],v,r.registers,n));
    eq(sum(m.map(q=>q.warps)),8);eq(unique(m.map(q=>hash(q.shape))).length,m.length);
    return m;
 });
 const headline=all.map(summary);
 for(let [i,d] of headline.entries()){
   eq(d.matrix,192*cases[i][2]);eq(d.distinct_inputs,ledger(cases[i][0]).total[4]);
 }
 for(let [i,[l,r]] of [[0,192],[192,312],[312,316],[0,316]].entries()){
   const table=raw.slice(l,r),keys=table.flatMap(t=>t.loop_sha256),q=table.map(x=>x.registers);
   const nums=headline.slice(l,r),hist=unique(nums.map(t=>t.min_spacing)).sort((a,b)=>a-b);
   const counts={builds:r-l,source:unique(table.map(t=>t.unit_sha256)).length,images:unique(table.map(t=>t.cubin_sha256)).length,
      distinct:unique(keys).length,loops:keys.length,matrix:sum(table.flatMap(t=>t.loops.map(u=>u.mma))),
      regs:[Math.min(...q),Math.max(...q)],spill_bytes:0,spacing:hist.map(n=>[n,nums.filter(t=>t.min_spacing===n).length]),
      static_summary:hash(nums),chains_sha256:hash(all.slice(l,r))};
   eq(counts,selections.counts[i]);
 }
 const pick={};
 for(let k of ['a60','a64']){
   const indices=range(192).filter(i=>cases[i][0]===k);
   pick[k]=indices.sort((i,j)=>headline[j].min_spacing-headline[i].min_spacing||
      headline[i].extra*headline[j].matrix-headline[j].extra*headline[i].matrix||
      raw[i].registers-raw[j].registers||i-j)[0];
 }
 const stripe=i=>all[i].find(v=>v.distinct_inputs===48);
 for(let k of ['61','69']){
   let match=range(raw.length).filter(i=>i>=192&&cases[i][0]==='a'+k&&stripe(i).gap===24);
   eq(match.map(i=>cases[i][1]),[57,59,69,71].map(j=>'mix'+j));
   const cost=i=>stripe(i).moves+stripe(i).padding;
   pick['a'+k]=match.sort((a,b)=>cost(a)-cost(b)||a-b)[0];
   pick['c'+k]=range(192).find(i=>cases[i][0]==='a'+k&&cases[i][1]==='col'&&cases[i][2]===32&&cases[i][3]==='plain'&&cases[i][4]==='-O1');
 }
 for(const [k,i] of Object.entries(pick)){
   const d=raw[i];
   eq(selections.choices[k],{index:i,case:d.case,image:d.cubin_sha256,ptx:d.ptx_sha256,source:d.unit_sha256,registers:d.registers,
      summary:headline[i],paths:all[i],no_branch:d.loop_sha256.map(h=>hash(traces[h].slice(0,-1)))});
 }
 for(let k of ['61','69']){
   const a=selections.choices['a'+k],b=selections.choices['c'+k];
   const slots=[b,a].map(t=>t.summary.extra+6144),delta=slots[0]-slots[1];
   eq([a.registers,delta],[b.registers,332]);
   eq(selections.pairs[k],{copies_saved:delta,iterations:2048,positions_per_job:170*2048*delta,
      static_slots:slots,same_except_last_branch:a.no_branch.filter(v=>b.no_branch.includes(v)).length});
 }
 eq([selections.device,selections.continuous],[false,null]);
 console.log('Verified paths',Object.keys(traces).length,'arms',pick);
}
if(require.main===module)run();
module.exports={analyze,run};
