'use strict';
const ok=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),c=require('node:crypto'),z=require('node:zlib');
const same=ok.deepEqual,root=fs.existsSync(path.resolve(__dirname,'../r67'))?'../':'../release/';
const read=k=>fs.readFileSync(path.resolve(__dirname,k)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const arr=n=>Array.from({length:n},(_,i)=>i),sum=v=>v.reduce((a,b)=>a+b,0);
const natural=x=>Number.isSafeInteger(x)&&x>=0;
const locked=(k,h)=>{let b=read(k);same(sha(b),h);return b};
const h67='5fb222a63402d087b445e56a6d3253933eebd881bb6b2728337d698284a2c88f';
const h102='7928dc923ddb56d1cfe67d644760246d4c13721e780e45b1961bc867cd72add7';
const h55='2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6';
const words=4177920,tensor=2139095040,ops=32768*tensor,g=3352000;
const pos=['q0','c1','c16','c24','c31','c32','c64','d1','d32'];
function chunks(c){
  ok(Number.isInteger(c)&&c>0&&c<=4096);
  let carry=0,base=Math.floor(4096/c);
  const list=arr(c).map(()=>{
    carry+=4096%c;
    if(carry>=c){carry-=c;return base+1}
    return base;
  });
  same(carry,0);same(sum(list),4096);
  return list;
}
function layout(){
 const table=[],seen=new Set();
 for(let r=0;r<128;r++){
   for(let col=0;col<64;col++){
      const w=2*(r>>6)+(col>>5),l=((r&7)<<2)+((col>>1)&3);
      const j=4*((r>>4)&3)+((col>>3)&3),h=((r>>2)&2)+(col&1);
      const k=((w*32+l)*16+j)*4+h;
      ok(k>=0&&k<8192&&!seen.has(k));seen.add(k);table.push([w,l,j,h]);
      const rr=64*(w>>1)+16*(j>>2)+(l>>2)+8*(h>>1);
      const cc=16*(w&1)+4*(j&3)+(l&3);
      same((rr*32+cc)*2+(h&1),r*64+col);
   }
 }
 same(seen.size,8192);
 return sha(JSON.stringify(table));
}
function design(){
 const functions={},args={},segments={};
 for(let key of pos){
    let count=key==='q0'?1:Number(key.substring(1)),v=chunks(count);
    const passes=v.map(n=>16*n),work=passes.map(k=>k*32640);
    same(sum(passes),65536);same(sum(work),tensor);
    args[key]=key==='q0'?[[32768]]:v.map((q,i)=>[8*q,Number(i!==0)]);
    functions[key]=key==='q0'?key:key.startsWith('c')?'carry':'scalar';
    segments[key]={launches:count,iterations:passes,tensor:work,extra_result_bytes:33423360*(count-1)};
 }
 const sources={q0:sha(read(root+'r61/q0.cu')),carry:sha(read('carry104.cu')),scalar:sha(read('scalar104.cu'))};
 return {device_run:false,observed_tops:null,r67:h67,r102:h102,grid:510,threads:128,tags:pos,
      functions,arguments:args,segments,ownership:layout(),words,tensor,logical:ops,ops_per_tensor:32768,
      goal_ops_ns:g,window_budget_ns_floor:Math.floor(ops/g),sources};
}
function flow(info){
 const {steps,registers:n,controls}=info;
 ok(natural(n)&&n>0&&n<=170);
 same(steps.length,260);same(controls.length,4);
 same(steps.map(r=>r[0]).concat(controls).sort((a,b)=>a-b),arr(264));
 const regs=arr(n),seen=new Map(),roles=new Map(),readOnly=new Set(),scale=new Set();
 const av=new Set(),bv=new Set(),dst=new Set(),diff=[];
 let rename=0;
 same(steps.filter(x=>x.length===3).length,3);
 same(steps.filter(x=>x.length===2).length,1);
 for(let turn=0;turn<2;turn++){
   let prev=-1;
   for(const x of steps){
     ok([2,3,7].includes(x.length)&&x.slice(1).every(k=>natural(k)&&k<n));
     ok(x[0]>prev);prev=x[0];
     const [slot,d,a,b,w,m,s]=x;
     if(x.length===3){regs[d]=regs[a];continue}
     if(x.length===2){regs[d]='ctr';continue}
     ok([d,a,b,w].every(v=>v%4===0&&v+3<n)&&m+1<n);
     for(const q of [a,b])for(let j=0;j<4;j++){readOnly.add(q+j);same(regs[q+j],q+j)}
     av.add(a);bv.add(b);dst.add(d);
     const id=a+','+b,last=seen.get(id);
     ok(Number.isInteger(regs[m])&&Number.isInteger(regs[s]));same(regs[m+1],regs[s]);scale.add(regs[s]);
     if(roles.has(a))same(roles.get(a),regs[m]);else roles.set(a,regs[m]);
     let now=slot+turn*264;
     if(last){
       for(let k=0;k<4;k++)same(regs[w+k],[last.i,k]);
       if(turn)diff.push(now-last.i);
     }
     if(!turn&&d!==w)rename++;
     for(let k=0;k<4;k++)regs[d+k]=[now,k];
     seen.set(id,{i:now,count:(last?last.count:0)+1});
   }
 }
 same([av.size,bv.size,readOnly.size,seen.size,scale.size,new Set(roles.values()).size],[4,4,32,16,1,4]);
 for(let val of seen.values())same(val.count,32);
 same([sum(diff),diff.length],[16*264,256]);
 return {slots:264,matrix:256,chains:seen.size,destinations:dst.size,updates:16,renames:rename,
       gap_positions:[Math.min(...diff),Math.max(...diff)]};
}
function inventory(j,recipe){
 same(j.device_run,false);
 same(Object.keys(j.images).sort(),['carry','q0','scalar']);
 for(const [k,pr] of Object.entries(j.images)){
   const {inventory:a,trace:t,flow:v}=j.backedges[k];
   const wide=k==='carry'?2:1;
   same(pr.source,recipe.sources[k]);same(pr.nt,128);same(t.registers,pr.reg);
   same(pr.reg,{q0:134,carry:114,scalar:142}[k]);
   same(v,flow(t));same([a.stack,a.spill_loads,a.spill_stores],[0,0,0]);
   same([a.loop_bytes,a.words_per_access,a.reloads.length*wide,a.writes.length*wide],[4224,wide,k==='q0'?0:64,64]);
   same(a.loops.map(x=>x.mma),[256,16]);same(a.loops[0].start,t.branch);
   same(a.loops[0].end-a.loops[0].start,4208);
   ok(a.reloads.every((p,i)=>natural(p)&&(!i||p>a.reloads[i-1])&&p*16<t.branch));
   ok(a.writes.every((p,i)=>natural(p)&&(!i||p>a.writes[i-1])&&p*16>a.loops[0].end&&p<a.instructions));
   if(k!=='q0')same(a.encoded_loop,'ebd8fd2cd460cb9c8cdfd613408858450cd2d74a6b2f5b0bf0e71879d68f0f4d');
 }
 same(j.backedges.carry.trace.steps,j.backedges.scalar.trace.steps);
 same(j.backedges.carry.trace.controls,j.backedges.scalar.trace.controls);
 const source=JSON.parse(read(root+'r61/host.json')).arms.q0;
 for(const k of ['reg','nt','image','source','ptx'])same(j.images.q0[k],source[k]);
}

function bins(arr){
 let t=0,r=0;
 const rows=arr.map(([len,n])=>{
   ok(natural(len)&&len&&natural(n));
   const a=t;t+=len;r+=n;return [a,t,n,r];
 });
 same(6*r,tensor);
 const i=rows.findIndex(([a,b,n])=>n>0),[left,right]=rows[i];
 function span(n){
    ok(natural(n)&&n>0);
    if(n===1)return [0,0];
    const [u,v]=rows.find(x=>x[3]>=n);
    return [Math.max(0,u-right),v-left];
 }
 const fixed=[500000,900000,1000000].map(ns=>{
    const required=Math.ceil(ns*g/32768);
    const l=sum(rows.filter(x=>x[1]<=left+ns).map(x=>x[2]));
    const h=sum(rows.filter(x=>x[0]<right+ns).map(x=>x[2]));
    return {ns,required,count:[Math.max(1,l),h],rank_ns:span(required)};
 });
 const sliding=[];
 for(let j=0;j<rows.length;j++){
    for(let k=j;k<rows.length;k++){
       const a=Math.max(rows[j][0],rows[k][0]-1e6),b=Math.min(rows[j][1],rows[k][1]-1e6);
       if(a>=b)continue;
       const total=rows[k][3]-rows[j][3]+rows[j][2];
       const slack=total-fixed[2].required;
       if(slack<0)continue;
       const edge_work=rows[j][2]+rows[k][2]-slack;
       sliding.push({pair:[j,k],open_start:[a,b],total,min_delay_ns:Math.max(0,a-right),
           edge_ns:b-a,slack,edge_work});
    }
 }
 return {one:{first:i,bracket_ns:[left,right],bins:rows.length,tensor:r,fixed,sliding},span};
}
function projection(){
 const traces=JSON.parse(z.gunzipSync(locked(root+'r55/fp4_bins.json.gz',h55))).map(bins);
 const projected=[];
 let best=null,head=-Infinity;
 function gcd(n,m){return !m?n:gcd(m,n%m)}
 for(let n=7;n<=128;n++){
    const lengths=chunks(n);
    const costs=traces.map(t=>lengths.map(x=>t.span(x*522240)));
    const segments_ns=costs.map(q=>[sum(q.map(v=>v[0])),sum(q.map(v=>v[1]))]);
    const early=sum(lengths.map((_,i)=>Math.min(...costs.map(q=>q[i][0]))));
    const late=sum(lengths.map((_,i)=>Math.max(...costs.map(q=>q[i][1]))));
    const lo=ops-g*late,hi=ops-g*early,den=g*(n-1);
    const div=gcd(Math.abs(lo),den);
    if(lo/den>head){head=lo/den;best=n}
    const whole=Math.min(...lengths),longer=lengths.filter(t=>t>whole).length;
    projected.push({n,whole,longer,segments_ns,combined_ns:[early,late],extra_result_bytes:8*words*(n-1),
         low_margin_ops:lo,high_margin_ops:hi,spare_ns_per_boundary:[lo/div,den/div]});
 }
 const cross=k=>traces.map((_,i)=>projected.find(p=>p.segments_ns[i][k]*g<=ops).n);
 return {input_sha:h55,device_run:false,physical_bound:false,observed_tops:null,first_windows:traces.map(x=>x.one),
    projected,first_possible:cross(0),first_conservative:cross(1),strongest_setup_margin:best,sweep:[7,128],
    ns_budget_floor:Math.floor(ops/g)};
}
function run(){
 const designFile=locked('design104.json','3871948e565fbed1bd629dedcb224f2af42f49c7a964619c08bff0a03a6a3161');
 const recipe=design();
 same(recipe,JSON.parse(designFile));
 const images=JSON.parse(locked('images104.json','33a926b694c39152d4c3497fd96f10789548487ca292825c6ebbb1c62186b5ff'));
 inventory(images,recipe);
 const estimate=projection();same(estimate,JSON.parse(read('prefix104.json')));
 let tests=0;
 for(let [tag,row] of Object.entries(images.backedges)){
   const v=row.trace;
   for(const x of v.steps){
      if(x.length!==7)continue;
      const prev=x[4];
      x[4]=x[2];
      try{ok.throws(()=>flow(v));tests++}finally{x[4]=prev}
   }
 }
 same(tests,768);
 console.log('Recomputed',words,'word map,',tests,'broken dependencies,',estimate.projected.length,
    'hypothetical split counts. No device timings.');
}
if(require.main===module)run();
module.exports={design,inventory,flow,chunks,projection};