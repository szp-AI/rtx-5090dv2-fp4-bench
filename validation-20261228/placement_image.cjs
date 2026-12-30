'use strict';
const A=require('node:assert/strict'),fs=require('node:fs'),p=require('node:path'),s=require('./six_study.cjs');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const src=fs.readFileSync(p.join(__dirname,'placement_trace.cu'),'ascii').replaceAll('\r\n','\n');
const names=['original','entry','exit','both','or','xor'];
const sections=Array.from(src.matchAll(/^    if\(\(threadIdx.x%32\)==0 && \(control&[12]u\)\)\{\n[\s\S]*?^    \}\n/gm),x=>x[0]);
function source(k){
 A.equal(sections.length,2);
 let v=src;
 if(['original','entry'].includes(k))v=v.replace(sections[1],'');
 if(['original','exit'].includes(k))v=v.replace(sections[0],'');
 if(k==='original'){
    v=v.replace('trace_orbit(','orbit(')
     .replace(', uint4* __restrict__ marks, unsigned control, unsigned slots','')
     .replace('slots!=16320u || marks==nullptr || ((unsigned long long)marks&15ull)!=0 || control<4u || control>65535u || ','')
 }
 if(k==='or'||k==='xor')v=v.replaceAll('(control<<16)+j','(control<<16)'+(k==='or'?'|':'^')+'j');
 return v
}
function inspect(k,d){
 const [unit,r,base,listing]=d;
 A.equal(unit,source(k));A.equal(r.source,sha(unit));
 A.equal(r.entry,k==='original'?'orbit':'trace_orbit');
 const b=Buffer.from(base,'base64');A.equal(sha(b),r.image);
 const code=s.section(b,r.entry),v=s.unpack(listing,code,r.entry);A.equal(sha(code),r.text);
 const loops=[],index=re=>v.flatMap((z,j)=>re.test(z)?[j]:[]);
 for(let i=0;i<v.length;i++){
   const m=v[i].match(/^BRA\.U UP0, (0x[0-9a-f]+)$/);
   if(m&&Number(m[1])<16*i)loops.push([Number(m[1])/16,i+1])
 }
 A.equal(loops.length,1);const [a,h]=loops[0],body=v.slice(a,h),bytes=code.subarray(16*a,16*h);
 A.equal(a*16,r.loop.start);A.equal((h-1)*16,r.loop.end);A.equal(h-a,r.loop.count);
 const mma='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
 A.equal(body.filter(x=>x.startsWith(mma)).length,256);
 const acc=new Set(body.filter(x=>x.startsWith(mma)).map(x=>x.split(' ')[1]));A.equal(acc.size,4);
 const sm=index(/, SR_VIRTUALSMID$/),clk=index(/, SR_GLOBALTIMERLO$/),store=index(/^STG\.E\.128 /),fp=index(/^STG\.E /);
 const matrices=index(/^OMMA\./);
 A.equal(sm.length,clk.length);A.equal(sm.length,store.length);A.equal(fp.length,16);
 const markers=sm.map((t,i)=>[t,clk[i],store[i]]);
 for(const [x,y,z] of markers)A(x<y&&y<z&&(z<matrices[0]||x>fp.at(-1)));
 const local=['LDL','STL'].map(t=>body.filter(x=>x.startsWith(t)).length);
 const stat={source:sha(unit),ptx:r.ptx,image:sha(b),text:sha(code),stats:r.stats,
      pc:a*16,loop:sha(bytes),length:body.length,local,short:matrices.length-256,markers,positions:v.length};
 return {stat,bytes,body}
}
function verify(q,file){
 A.equal(q.format,'placement-image-1');A.equal(q.qualified,null);A.equal(q.gpu_runs,0);
 const a=q.images;A.deepEqual(Object.keys(a).sort(),names.slice().sort());
 A.equal(a.original.source,'08a5694b0df43dc9859ec032bb802128b3fdd343a96c86957a85261d2310f085');
 A.equal(a.original.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
 A.notEqual(a.or.loop,a.original.loop);
 const raw=file?s.read(file):null,seen={};
 for(const [i,k] of names.entries()){
   const v=a[k];A.equal(sha(source(k)),v.source);
   A.deepEqual(v.stats,i<4?[40,0,0,0]:[40,8,24,24]);A.deepEqual(v.local,i<4?[0,0]:[6,3]);
   A.equal(v.length,i<4?263:314);A.equal(v.loop,i<4?a.original.loop:a.or.loop);
   A.equal(v.short,i<3?8:9);
   A.deepEqual(v.markers.map(([x])=>Number(x>v.pc/16)),[[],[0],[1],[0,1],[0,1],[0,1]][i]);
   if(raw){
     seen[k]=inspect(k,raw[k]);A.deepEqual(seen[k].stat,v);
     const ref=seen[i<4?'original':'or'];
     A(seen[k].bytes.equals(ref.bytes));A.deepEqual(seen[k].body.slice(0,-1),ref.body.slice(0,-1))
   }
 }
}
// Generate markers by launching no code. Enumerate physical threads, including
// the lanes which cannot write, and independently decode in reverse slot order.
function buffers(){
 let cases=0;
 for(const mode of [0,1,2,3])for(const seq of [1,16383]){
   const ctl=4*seq+mode,slots=Buffer.alloc(16320*16,255);let written=0;
   for(let block=0;block<1020;block++)for(let t=0;t<256;t++){
     if(t%32!==0)continue;
     for(let phase=0;phase<2;phase++)if(ctl&(1<<phase)){
        const j=block*8+(t>>>5)+phase*8160;
        const u=ctl*65536+j;
        A.equal(u,((ctl<<16)|j)>>>0);A.equal(u,((ctl<<16)^j)>>>0);
        A.equal(slots.readUInt32LE(16*j+4),0xffffffff);
        slots.writeUInt32LE(11+(block%170)*5,16*j);slots.writeUInt32LE(u,16*j+4);
        slots.writeBigUInt64LE((1n<<32n)-1000n+BigInt(t+phase*5000),16*j+8);
        written++
     }
   }
   let seen=0;
   for(let j=16319;j>=0;j--){
      const offset=j*16,phase=Number(j>=8160);
      if(!(mode&(1<<phase))){A(slots.subarray(offset,offset+16).every(b=>b===255));continue}
      const key=slots.readUInt32LE(offset+4);
      A.equal(key&65535,j);A.equal(key>>>16,ctl);
      const owner=Math.floor((j%8160)/8);
      A.equal(slots.readUInt32LE(offset),11+5*(owner%170));seen++;
      if(mode===3&&phase)A.equal(slots.readBigUInt64LE(offset+8)-slots.readBigUInt64LE(offset+8-8160*16),5000n)
   }
   A.equal(written,seen);A.equal(seen,[0,8160,8160,16320][mode]);cases++
 }
 return cases
}
if(require.main===module){
 verify(JSON.parse(fs.readFileSync(p.join(__dirname,'placement_image.json'))),process.argv[2]);
 A.equal(buffers(),8);console.log('Trace format and '+names.length+' images checked. No GPU run.')
}
module.exports={verify,source,buffers,inspect};
