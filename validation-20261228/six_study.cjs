'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const sha=data=>require('node:crypto').createHash('sha256').update(data).digest('hex');
const read=p=>JSON.parse(z.gunzipSync(fs.readFileSync(p)));
const enc=v=>JSON.stringify(v,(k,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
const sort=(x,y)=>x-y;
const count=(xs,f)=>xs.reduce((n,x)=>n+Number(f(x)),0);
function plans(){
 const orders=[];
 function extend(prefix,left){
   if(left.length){for(const s of left)extend(prefix+s,left.replace(s,''));return}
   // Canonical tours first enter the square at zero and the pair at four.
   if(prefix.replace(/[45]/g,'').startsWith('0')&&prefix.indexOf('4')<prefix.indexOf('5'))orders.push(prefix);
 }
 extend('','012345');assert.equal(orders.length,90);
 const map={};
 for(const m of 'hv')for(const cap of [false,true])for(const mode of ['plain','uint','reread'])
   for(const [guard,w] of [['bits',0],['div',0],['div',8]])
     map[['control',m,mode,guard+w,Number(cap)].join('_')]={m,o:'012345',u:32,w,guard,mode,cap};
 for(const m of 'hv')for(const o of orders)for(const u of [16,32,64])
   map[[m,o,u].join('_')]={m,o,u,w:0,guard:'bits',mode:'reread',cap:false};
 return map
}
function section(b,entry='orbit'){
 assert(['orbit','trace_orbit'].includes(entry));
 assert.equal(b.subarray(0,8).toString('hex'),'7f454c4602010141');assert.equal(b.readUInt16LE(18),190);
 assert.equal(b.readUInt32LE(48),0x06007802);
 const read=p=>Number(b.readBigUInt64LE(p)),base=read(40),count=b.readUInt16LE(60);
 assert.equal(b.readUInt16LE(58),64);assert(base>0&&base+count*64<=b.length);
 const names=read(base+b.readUInt16LE(62)*64+24),sections=[];
 for(let i=0;i<count;i++){
   const offset=base+i*64,start=names+b.readUInt32LE(offset);
   if(!(read(offset+8)&4))continue;
   assert.equal(b.toString('ascii',start,b.indexOf(0,start)),'.text.'+entry);
   const from=read(offset+24),size=read(offset+32);
   assert(0<size&&from+size<=b.length&&size%16===0);sections.push(b.subarray(from,from+size))
 }
 assert.equal(sections.length,1);return sections[0]
}
function unpack(s,code,entry='orbit'){
 assert(['orbit','trace_orbit'].includes(entry));
 const lines=s.split('\n').map(x=>x.trim()),result=[];
 assert.equal(lines.filter(x=>x.includes('Function :')).length,1);
 assert(lines.some(x=>x==='Function : '+entry)&&lines.some(x=>/^\.target\s+sm_120a$/.test(x)));
 for(let i=0;i<lines.length;i++){
   const a=lines[i].match(/^\/\*([0-9a-f]+)\*\/\s+(.+?)\s*;\s+\/\* (0x[0-9a-f]+) \*\/$/);
   if(!a)continue;
   const p=parseInt(a[1],16);
   assert.equal(p,result.length*16);
   assert.equal(BigInt(a[3]),code.readBigUInt64LE(p));
   assert.equal(BigInt(lines[++i].match(/^\/\* (0x[0-9a-f]{16}) \*\/$/)[1]),code.readBigUInt64LE(p+8));
   result.push(a[2])
 }
 assert.equal(result.length*16,code.length);
 return result
}
const mma='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
const pad='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ';
function hist(x){
 const h=new Map();for(const t of x)h.set(t,(h.get(t)||0)+1);
 return [...h.entries()].sort(([x],[y])=>x-y)
}
function audit(key,d,caseDef){
 const [rec,data,text]=d;
 assert.deepEqual(rec.plan,caseDef);
 const bin=Buffer.from(data,'base64'),code=section(bin);
 assert.equal(sha(bin),rec.image);assert.equal(sha(code),rec.text);
 const ops=unpack(text,code);
 const back=[];
 for(let i=0;i<ops.length;i++){
    const m=ops[i].match(/\bBRA(?:\.U)?\b.*(0x[a-f0-9]+)$/);
    if(m&&parseInt(m[1],16)<16*i){
      const lo=parseInt(m[1],16)/16;
      if(ops.slice(lo,i).some(t=>t.startsWith(mma)))back.push([lo,i])
    }
 }
 assert.equal(back.length,1);
 const [lo,hi]=back[0],loop=ops.slice(lo,hi+1),body=code.subarray(lo*16,(hi+1)*16);
 const mat=loop.filter(t=>t.startsWith(mma)).map(t=>t.slice(mma.length).split(', '));
 const dest=mat.map(t=>parseInt(t[0].slice(1),10));
 const pads=count(loop,t=>t===pad),other=loop.length-pads-dest.length;
 const targets=[...new Set(dest)].sort(sort);
 assert.deepEqual(rec.loop,{start:lo*16,end:hi*16,count:loop.length,mma:mat.length,pads,other,destinations:targets});
 assert.equal(mat.length,6*caseDef.u);
 const row=[rec.source,rec.ptx,rec.image,rec.text,rec.reg,rec.stack,rec.loads,rec.stores,ops.length,
   mat.length,pads,other,targets.length,sha(body)];
 if(key.startsWith('control_'))return row;
 assert.equal(count(ops,s=>s.startsWith(mma)),mat.length+12);
 assert.equal(count(ops,s=>s.startsWith('STG.E ')),24);
 assert(!ops.some(s=>/\b(LDL|STL)\b/.test(s)));
 const size=caseDef.u,kind=caseDef.m;
 const loads=ops.filter(s=>s.startsWith('LDG.'));
 assert.equal(loads.length,kind==='h'?12:13);assert.equal(count(loads,z=>z.includes('.128.')),7);
 assert.equal(ops[hi],'BRA.U UP0, 0x'+(lo*16).toString(16));
 assert(loop.includes('UIADD3 UR4, UPT, UPT, UR4, 0x'+size.toString(16)+', URZ'));
 assert(loop.includes('UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT')&&ops.slice(0,lo).includes('UMOV UR4, URZ'));
 // Resolve each visible control through prior MOV definitions, walking
 // backwards rather than substituting into the text. Compare wrapped use.
 const codes=loop.concat(loop),indexes=[];
 for(let i=0;i<loop.length;i++)if(loop[i].startsWith(mma))indexes.push(i);
 const transfers=[];
 for(let i=0;i<codes.length;i++){
   if(!codes[i].startsWith('MOV '))continue;
   const pair=codes[i].match(/^MOV R(\d+), R(\d+)(?:\.reuse)?$/);
   assert(pair);transfers.push([i,Number(pair[1]),Number(pair[2])]);
 }
 transfers.reverse();
 function original(t,r){
   for(const [at,dest,source] of transfers)if(at<t&&r===dest)r=source;
   return r
 }
 const byDest=new Map(),reuse=[0,0,0,0,0],adjacency=[0,0],regs=Array.from({length:6},()=>new Set()),gaps=[];
 for(let i=0;i<dest.length;i++){
    const parts=mat[i];assert.equal(parts.length,8);assert.equal(parts[6],'URZ');assert.equal(parts[7],'0x0');
    const fields=parts.slice(0,6).map((s,j)=>{
       const r=s.match(/^R(\d+)(\.reuse)?$/);assert(r);
       if(j&&r[2])reuse[j-1]++;
       const v=Number(r[1]),n=original(indexes[i],v);
       assert.equal(n,original(indexes[i]+loop.length,v));
       if(j<4)assert.equal(n,v);
       regs[j].add(n);return n
    });
    assert.equal(fields[0],fields[3]);
    const d=dest[i];
    if(!byDest.has(d))byDest.set(d,fields);else assert.deepEqual(byDest.get(d),fields);
    let before=i;
    do{before=(before+dest.length-1)%dest.length}while(dest[before]!==d);
    gaps.push((i+dest.length-before)%dest.length);
 }
 for(let i=0;i<mat.length;i++)for(let j=0;j<2;j++)
   if(parseInt(mat[i][j+1].slice(1),10)===parseInt(mat[(i+1)%mat.length][j+1].slice(1),10))adjacency[j]++;
 assert.equal(byDest.size,6);
 const a=kind==='h'?3:4;
 assert.deepEqual(regs.map(t=>t.size),[6,a,7-a,6,a,2]);
 const busy=new Set();
 for(const group of regs.slice(0,3))for(const r of group){
   assert(r%4===0&&!busy.has(r));for(let k=0;k<4;k++)busy.add(r+k)
 }
 for(const ar of regs.slice(4))for(const r of ar)assert(!busy.has(r));
 for(const r of targets)assert.equal(count(dest,t=>t===r),size);
 const moves=count(loop,t=>t.startsWith('MOV '));assert.equal(moves+3,other);
 return row.concat([moves,hist(gaps),reuse,adjacency])
}
function inverse(m){
 const seen=new Uint8Array(32*32*24);
 for(let t=0;t<3*8192;t++){
    const panel=t>>13,row=(t>>6)&127,col=t&63,i=row>>4,j=col>>3;
    const who=4*(row%8)+(col%8>>1),component=2*((row>>3)&1)+(col&1);
    let w,slot;
    if(panel<2){w=panel*16+4*(i>>1)+(j>>1);slot=(i%2)*2+j%2}
    else if(m==='h'){w=i*4+(j>>1);slot=4+j%2}
    else {w=(i>>1)*8+j;slot=4+i%2}
    const loc=24*(w*32+who)+slot*4+component;
    assert.equal(seen[loc],0);seen[loc]=1
 }
 assert(seen.every(x=>x===1));
 return [seen.length,seen.length*170]
}
function run(q,dir){
 assert.equal(q.format,'six-images-1');assert.equal(q.passed,null);assert.equal(q.gpu_runs,0);
 assert.equal(q.outputs,510*8192);assert.equal(q.work,q.outputs*2*128*65536);
 assert.equal(q.work,170*32*6*32768*65536);
 assert.deepEqual(q.coverage,[inverse('h'),inverse('v')]);
 const cases=plans(),keys=Object.keys(cases);
 assert.equal(sha(enc(cases)),q.plan_sha);
 assert.deepEqual(Object.keys(q.details).sort(),keys.slice().sort());
 if(dir)for(let i=0;i<keys.length;i+=12){
   const data=read(path.join(dir,'batch-'+String(i).padStart(3,'0')+'.json.gz'));
   assert.deepEqual(Object.keys(data).sort(),keys.slice(i,i+12).sort());
   for(const [k,v] of Object.entries(data)){
     const computed=audit(k,v,cases[k]);assert.deepEqual(computed,q.details[k],k)
   }
 }
 const out=[];
 for(const layout of 'hv'){
  assert.deepEqual(q.details[layout+'_012345_32'].slice(0,14),q.details['control_'+layout+'_reread_bits0_0']);
  for(const unroll of [16,32,64]){
   const rows=keys.filter(k=>!k.startsWith('control')&&cases[k].m===layout&&cases[k].u===unroll).map(k=>q.details[k]);
   assert.equal(rows.length,90);
   const shortest=[],short=[];
   for(const r of rows){
     assert.equal(r.length,18);assert(r[4]<=64&&r[4]>0);assert.deepEqual(r.slice(5,8),[0,0,0]);assert.equal(r[12],6);
     const gaps=r[15].flatMap(([d,n])=>Array(n).fill(d));assert.equal(gaps.length,unroll*6);
     assert.equal(gaps.reduce((t,d)=>t+d,0),36*unroll);assert.equal(r[9],unroll*6);
     assert.equal(r[14]+3,r[11]);for(const t of [0,1,2,3,13])assert(/^[0-9a-f]{64}$/.test(r[t]));
     shortest.push(Math.min(...gaps));short.push(count(gaps,d=>d<6));
   }
   const unique=k=>new Set(rows.map(r=>r[k])).size,bin=k=>hist(rows.map(r=>r[k]));
   out.push({layout,unroll,count:rows.length,images:unique(2),bodies:unique(13),programs:unique(3),
     regs:bin(4),moves:bin(14),near:hist(shortest),pad:bin(10),control:bin(11),
     peak_min_gap:Math.max(...shortest),fewest_short:Math.min(...short)});
  }
 }
 assert.deepEqual(out,q.summary);return out;
}
if(require.main===module){
 const q=read(path.join(__dirname,'six_study.json.gz'));
 run(q,process.argv[2]);console.log('Verified all 576 rows, two inverse layouts'+(process.argv[2]?' and all cached images.':'.'))
}
module.exports={run,plans,audit,section,unpack,read,inverse};
