'use strict';
const A=require('node:assert/strict'),P=require('node:path'),fs=require('node:fs');
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const s=require('./six_study.cjs');
const asc=k=>fs.readFileSync(P.join(__dirname,k),'ascii').replaceAll('\r\n','\n');
const codes=[0x7654,0x7250,0x3610,0x3254],plans={};
for(const [tag,k] of [['q0',4],['c8x64',2]])
 for(let m=0;m<1<<k;m++)for(const late of [0,1])for(const shared of [0,1]){
    if(shared&&(m&(m-1))===0)continue;
    plans[[tag,late,m,shared].join('_')]={tag,k,late,m,shared}
 }
function unit({tag,k,late,m,shared}){
 const q=k===4;
 let x=asc(q?'basis_q0.cu':'basis_c8.cu').replace(/^    unsigned sc\d; asm volatile[^\n]+\n/gm,'').replace(/,sc\d,s\);/g,',s,s);');
 if(!late){
    const tail=x.lastIndexOf('    {\n    const unsigned '),end=x.indexOf('    #pragma unroll\n    for(int j=',tail);
    A(tail>0&&end>tail);x=x.slice(0,tail)+x.slice(end);A(x.endsWith('    }\n}\n'));
    const n=q?'blockIdx.x':'tile';
    x=x.slice(0,-8)+'}\n';x=x.replace('desc+='+n+'*9;','desc+='+n+'*9; out+='+n+'*8192;')
 }
 let ins='';
 for(let i=0;i<k;i++)if(m&(1<<i)){
    const v=codes[shared?0:i].toString(16),r=q?'m['+i+']':'m'+i;
    ins+='    unsigned sc'+i+'; asm volatile("prmt.b32 %0,%1,%1,0x'+v+';" : "=r"(sc'+i+') : "r"(s));\n';
    const key=','+r+',s,s);';A.equal(x.split(key).length,q?5:7);
    x=x.replaceAll(key,','+r+',sc'+i+',s);')
 }
 const start=q?'    #pragma unroll 16\n':'        if(n==1){';
 A.equal(x.split(start).length,2);return x.replace(start,ins+start)
}
function inverse(k){
 const a=Buffer.alloc(4177920*4,255);
 for(let dest=0;dest<4177920;dest++){
    const panel=dest>>13,r=(dest>>6)&127,c=dest&63;
    const row=r>>4,col=c>>3,blockWarp=Math.floor(row/k)*(8/k)+Math.floor(col/k);
    const warp=panel*(8/k)**2+blockWarp,frag=(row%k)*k+col%k;
    const lane=4*(r%8)+((c%8)>>1),part=2*((r>>3)%2)+c%2;
    const slot=4*(32*(k*k*warp+frag)+lane)+part;
    A.equal(a.readUInt32LE(slot*4),0xffffffff);a.writeUInt32LE(dest,slot*4)
 }
 return sha(a)
}
const sort=(a,b)=>a-b;
function hist(x){
 const h=new Map();
 for(const a of x)h.set(a,1+(h.get(a)||0));
 return [...h.entries()].sort(([x],[y])=>x-y)
}
function trace(ops,body,k){
 const named=[],actual=[],dest=new Set(),groups=new Set(),srcA=new Set(),srcB=new Set(),used=new Set();
 for(const [i,[d,a,b,c]] of ops.entries()){
    srcA.add(a);srcB.add(b);dest.add(d);groups.add(a+','+b);
    for(const base of [a,b,c,d]){
      A.equal(base%4,0);
      for(let j=0;j<4;j++)used.add(j+base)
    }
    // Find the last producer of C directly, crossing the loop boundary.
    function previous(reg){
       for(let j=1;j<=ops.length;j++)if(ops[(i+ops.length-j)%ops.length][0]===reg)return j;
       A.fail('missing value')
    }
    named.push(previous(d));
    const lag=previous(c),last=ops[(i+ops.length-lag)%ops.length];
    A.equal(last[1],a);A.equal(last[2],b);
    for(let j=1;j<lag;j++){
       const prev=ops[(i+ops.length-j)%ops.length];
       A(prev[1]!==a||prev[2]!==b)
    }
    actual.push(lag)
 }
 A.equal(groups.size,k*k);A.equal(srcA.size,k);A.equal(srcB.size,k);
 A.equal(used.size,4*(2*k+dest.size));
 for(const op of ops)for(const p of op.slice(4))A(!used.has(p));
 for(const line of body)if(!line.startsWith('OMMA.')){
    A(!/\b(LD|ST)[A-Z.]/.test(line));
    for(const m of line.matchAll(/\bR(\d+)\b/g))A(!used.has(Number(m[1])))
 }
 return {actual:hist(actual),by_name:hist(named),chains:groups.size,names:dest.size,shift:ops.filter(v=>v[0]!==v[3]).length}
}
function inspect(k,data){
 const [x,r,raw,txt]=data,plan=plans[k];
 A.equal(unit(plan),x);A.equal(sha(x),r.source);
 const b=Buffer.from(raw,'base64'),code=s.section(b),v=s.unpack(txt,code);A.equal(sha(b),r.image);A.equal(sha(code),r.text);
 const ranges=[];
 for(let j=0;j<v.length;j++){
    const m=v[j].match(/(?:^| )BRA(?:\.U)? .*?(0x[0-9a-f]+)$/);
    if(!m||Number(m[1])>=16*j)continue;
    const start=Number(m[1])/16,t=v.slice(start,j+1);
    const u=t.filter(z=>z.startsWith('OMMA.'));
    if(u.length)ranges.push([start,j+1,t,u])
 }
 ranges.sort((a,b)=>b[3].length-a[3].length);
 A.deepEqual(ranges.map(x=>x[3].length),plan.k===4?[256,16]:[256]);
 const [a,end,body,lines]=ranges[0];
 const row=r.loops.find(q=>q.mma===256);A.equal(a*16,row.start);A.equal(end*16,row.end+16);
 const ids=[];
 v.forEach((t,i)=>{
    if(!t.startsWith('PRMT '))return;
    const parts=t.replaceAll('.reuse','').split(', ');A(i<a);A.equal(parts[1],parts[3]);
    const sel=Number(parts[2]);
    for(let j=0;j<4;j++){
       const q=(sel>>4*j)%16;A(q<8&&q%4===j)
    }
    ids.push(sel)
 });
 const loads=v.filter(x=>x.startsWith('LDG.'));A.equal(loads.length,1+3*plan.k);A.equal(loads.filter(x=>x.includes('.128.')).length,2*plan.k);
 A.equal(v.filter(z=>z.startsWith('STG.E ')).length,4*plan.k**2);
 const ops=lines.map(z=>[...z.matchAll(/\bR(\d+)\b/g)].map(t=>Number(t[1])));
 const t=r.stats.slice(1).some(Boolean)?null:trace(ops,body,plan.k);
 return {source:r.source,ptx:r.ptx,image:r.image,text:r.text,stats:r.stats,trace:t,main:sha(code.subarray(16*a,16*end)),
         length:end-a,moves:body.filter(t=>t.startsWith('MOV ')).length,loads:loads.length,
         extra:v.filter(t=>t.startsWith('OMMA.')).length-256,identities:ids.sort(sort)}
}
function verify(q,cache,folder){
 A.equal(q.format,'basis-1');A.equal(q.qualified,null);A.equal(q.gpu_runs,0);
 A.equal(q.words,4177920);A.equal(q.work,32768*65536*16*2040);A.equal(q.work,32768*65536*4*8160);
 A.equal(q.series,'5b6ee5856cbdedd70470e443a743558fff1f50948f5eee22a2e850c0554c021e');
 const z=q.rows;
 A.equal(z.q0_0_0_0.image,'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30');
 A.equal(z.c8x64_0_0_0.image,'2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2');
 if(folder){
    const policy=fs.readFileSync(P.join(folder,'policy74.json'),'ascii').trimEnd();
    A.equal(sha(policy),q.series);A.equal(JSON.parse(policy).kernel,z.q0_0_0_0.image)
 }
 A.deepEqual(q.addresses,{q0:inverse(4),c8x64:inverse(2)});
 A.deepEqual(Object.keys(z).sort(),Object.keys(plans).sort());A.equal(Object.keys(z).length,64);
 const labels=[],records=cache?s.read(cache):null;
 for(const [k,opt] of Object.entries(plans)){
    const r=z[k];A.equal(r.source,sha(unit(opt)),k);
    if(records)A.deepEqual(inspect(k,records[k]),r,k);
    const want=codes.filter((_,i)=>(1<<i)&opt.m);
    A.deepEqual(r.identities,opt.shared?[codes[0]]:want.sort(sort));
    A.equal(!r.trace,r.stats.slice(1).some(Boolean));
    labels.push(opt.tag+','+(!r.trace?'spills':r.trace.actual.length===1?'uniform':'other'));
    if(r.trace)for(const tag of ['actual','by_name']){
       const a=r.trace[tag];A.equal(a.reduce((u,[k,v])=>u+v,0),256);
       A.equal(a.reduce((u,[k,v])=>u+k*v,0),256*(tag==='actual'?r.trace.chains:r.trace.names))
    }
 }
 const cnt=Array.from(new Set(labels)).sort().map(n=>[...n.split(','),labels.filter(k=>k===n).length]);
 A.deepEqual(cnt,q.counts);
 A.deepEqual(z.q0_0_0_0.trace.actual,[[4,1],[12,1],[15,8],[16,236],[17,8],[20,1],[28,1]]);
 A.equal(z.q0_0_0_0.trace.by_name.at(-1)[0],148);
 for(const [key,n,reg]of [['q0_1_7_0',16,110],['c8x64_1_1_0',4,40]]){
    A.deepEqual(z[key].stats,[reg,0,0,0]);A.equal(z[key].length,261);
    A.equal(z[key].moves,0);A.deepEqual(z[key].trace.actual,[[n,256]]);A.equal(z[key].extra,n===16?16:8)
 }
}
if(require.main===module){
 verify(JSON.parse(asc('basis.json')),process.argv[2],process.argv[3]);
 console.log('All producer chains, reverse output maps and 64 sources checked. No timings.')
}
module.exports={verify,unit,inspect,trace,plans};
