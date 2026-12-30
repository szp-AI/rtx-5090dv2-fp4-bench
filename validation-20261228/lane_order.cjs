'use strict';
// Read the full cache as inert bytes, including the two words in each SASS line.
const fs=require('node:fs'),P=require('node:path'),a=require('node:assert/strict'),zip=require('node:zlib');
const HERE=__dirname,ROOT=HERE;
const common=require(P.join(ROOT,'six_study.cjs')),chains=require(P.join(ROOT,'basis.cjs'));
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const doc=JSON.parse(fs.readFileSync(P.join(HERE,'lane_order.json')));
const parent=fs.readFileSync(P.join(ROOT,'basis_q0.cu'),'ascii').replaceAll('\r','');
a.equal(sha(parent),'8cbd402cc6fb6d7af733b902395920280d3e00bcc3ed4bd8c26ca915a880b8b0');
const label=(size,n)=>size+'_'+n.toString(2).padStart(4,'0');
function emit(size,n){
 const i=parent.indexOf('    #pragma unroll 16\n'),j=parent.indexOf('    {\n    const unsigned l=',i);
 const calls=parent.split('\n').filter(x=>x.startsWith('    op(acc[')).map(x=>x+'\n');
 a(calls.length===16&&j>i);
 let body='';
 for(let i=0;i<16;i++){
   const r=Math.floor(i/(4*size))*size+i%size;
   const v=(Math.floor(i/size)%4)+(n>>(3-r)&1)*2;
   const c=[0,3,1,2][v%4];body+=calls[4*r+c]
 }
 const direct=calls.join('');
 return parent.slice(0,i)+'    #pragma unroll 1\n    for(int k=0;k<n/8;k++){\n'+direct+
   body.repeat(14)+direct+'    }\n    if(n==1){\n'+direct.repeat(2)+'    }\n'+parent.slice(j)
}
function readOne(size,n,whole,f){
 const [src,r,payload,raw]=whole;
 a.equal(src,emit(size,n));a.equal(sha(src),f.source);a.equal(r.ptx,f.ptx);
 const b=Buffer.from(payload,'base64'),code=common.section(b);
 a.equal(sha(b),f.image);a.equal(sha(code),f.text);
 a.equal(r.image,f.image);a.equal(r.text,f.text);a.equal(r.source,f.source);a.deepEqual(r.stats,[109,0,0,0]);
 const full=common.unpack(raw,code);
 const tail=full.findIndex(x=>x==='@P1 BRA 0x880');
 a.equal(tail,396);
 const body=full.slice(136,tail+1);
 const start=136*16,stop=(tail+1)*16;
 const hot=Buffer.from(code.subarray(start,stop)),outer=Buffer.concat([code.subarray(0,start),code.subarray(stop)]);
 a.equal(sha(hot),f.main);a.equal(hot.length,4176);a.equal(outer.length,4400);
 const lines=body.filter(t=>t.startsWith('OMMA.'));
 a.equal(lines.filter(t=>t.split(', ')[5].endsWith('.reuse')).length,254);
 a.equal(lines.length,256);a.equal(full.filter(t=>t.startsWith('OMMA.')).length,288);
 const ops=lines.map(z=>[...z.matchAll(/\bR(\d+)\b/g)].map(m=>Number(m[1])));
 const stats=chains.trace(ops,body,4);
 a.equal(stats.names,16);a.equal(stats.chains,16);a.equal(stats.shift,0);a.deepEqual(stats.actual,f.spacing);
 const destinations=new Map(),flags=[],norm=[];
 let nn=0;
 for(const [pos,line]of body.entries()){
    const word=Buffer.from(hot.subarray(pos*16,pos*16+16));
    if(line.startsWith('OMMA.')){
       const [dest,,srcB]=ops[nn],expected=ops[(nn+1)%256][2]===srcB;
       a.equal((word[15]&8)!==0,expected);
       a.equal(line.split(', ')[2].endsWith('.reuse'),expected);
       if(expected)flags.push(pos);
       word[15]&=247;
       if(!destinations.has(dest))destinations.set(dest,[]);
       destinations.get(dest).push(nn);
       nn++
    }
    norm.push(word)
 }
 a.equal(flags.length,f.hints);
 return {outer,destinations,flags,norm}
}
function lex(x,y){
 for(let k=0;k<x.length;k++)if(x[k]!==y[k])return x[k]-y[k];
 return 0
}
function match(size,rows,f){
 let anchor=null,slots=null;
 for(let i=0;i<8;i++){
    const x=rows[i],y=rows[15-i];
    a.deepEqual(x.flags,y.flags);
    // Compare 128-bit values in unsigned little endian order.
    const bytes=Buffer.concat(x.norm.flatMap((word,k)=>{
      const u=y.norm[k];
      for(let j=15;j>=0;j--)if(word[j]!==u[j])return word[j]<u[j]?[word,u]:[u,word];
      return [word,u]
    }));
    const loc=Array.from(x.destinations,([d,v])=>[d,[v,y.destinations.get(d)].sort(lex)]).sort((u,v)=>u[0]-v[0]);
    if(i===0){anchor=bytes;slots=loc}
    a.deepEqual(slots,loc);a(bytes.equals(anchor));
    a.equal(sha(bytes),f.balanced);a.equal(sha(JSON.stringify(loc)),f.destinations)
 }
 // Classify the positions by direct experiments flipping a row choice.
 const active=[0,0,0,0],flip=[0,0,0];let fixed=0;
 for(let k=0;k<261;k++){
    const changed=[],labels=[];
    for(let bit=0;bit<4;bit++){
       if(rows.some((x,i)=>!x.norm[k].equals(rows[i^(8>>bit)].norm[k])))changed.push(bit);
       if(rows.some((x,i)=>x.flags.includes(k)!==rows[i^(8>>bit)].flags.includes(k)))labels.push(bit)
    }
    if(changed.length){a.equal(changed.length,1);active[changed[0]]++}else fixed++;
    if(labels.length){a.deepEqual(labels,[changed[0],changed[0]+1]);flip[labels[0]]++}
 }
 a.deepEqual(f.one_row,active);a.deepEqual(f.neighbors,flip);a.equal(f.identical,fixed);
}
function receipt(raw){
 const out=[];
 for(const d of [0,1,2])for(const n of [1,16384,32768]){
    if(d<2&&n!==32768)continue;
    out.push('case '+d+' '+n);
    for(let i=0;i<32;i++){
       if(d===2)out.push([i,128,n,0,0,0].join(' '));
       if(n===32768&&i%16%5===0){
          const errors=d===2?510*4*2*16*8:0;
          out.push([i,128,n,3,errors,errors].join(' '))
       }
    }
 }
 out.push('SCALAR ONLY PASS','');
 if(raw!==undefined)a.equal(raw.replaceAll('\r',''),out.join('\n'));
 return sha(out.join('\n'))
}
function verify(d,cache,transcript){
 a.deepEqual([d.version,d.registers,d.outside_bytes,d.main_bytes,d.device_runs,d.qualified],[1,109,4400,4176,0,null]);
 a.equal(d.ops,70093866270720);a.equal(d.words,4177920);
 a.equal(d.host.receipt,receipt(transcript));a.equal(d.host.words,96*d.words);a.equal(d.host.changed,d.words/8);
 a.equal(d.marks,sha(fs.readFileSync(P.join(HERE,'column_marks.json'),'utf8').trim()));
 a.equal(Object.keys(d.programs).length,32);
 if(cache)a.deepEqual(Object.keys(cache).sort(),Object.keys(d.programs).sort());
 let first;
 for(const size of [2,4]){
   const rows=[],f=d.families[size];
   a.deepEqual(f.neighbors,[56,size===4?56:0,56]);a.equal(f.identical,35);a.deepEqual(f.one_row,[56,56,56,58]);
   for(let n=0;n<16;n++){
      const key=label(size,n),v=d.programs[key];a.equal(sha(emit(size,n)),v.source);
      const transitions=n^(n>>1),cnt=[1,2,4].filter(t=>!(transitions&t)&&(size===4||t!==2)).length;
      a.equal(v.hints,cnt*56);
      if(n<8)a.deepEqual(f.pairs[n],[key.slice(2),v.hints]);
      a.equal(v.spacing.reduce((m,[g,n])=>m+g*n,0),4096);
      if(cache){
         const r=readOne(size,n,cache[key],v);
         if(!first)first=r.outer;
         a(first.equals(r.outer));a.equal(sha(r.outer),d.outside);rows.push(r)
      }
   }
   if(cache)match(size,rows,f)
 }
 return true
}
if(require.main===module){
 const file=process.argv[2],src=file?JSON.parse(zip.gunzipSync(fs.readFileSync(file))):undefined;
 verify(doc,src,file?fs.readFileSync(process.argv[3],'ascii'):undefined);
 console.log('All 32 sparse FP4 programs.',src?'Binary, pair, chain and CPU checks passed.':'Aggregates verified.')
}
module.exports={verify,doc,emit,receipt};
