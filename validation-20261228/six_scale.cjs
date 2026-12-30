'use strict';
const A=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const S=require('./six_study.cjs');
const H=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const enc=v=>JSON.stringify(v,(k,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
const src=f=>fs.readFileSync(path.join(__dirname,f),'ascii').replaceAll('\r\n','\n');
const catalog=S.plans();
const plans={};
for(const t of ['prmt','xor','mov'])for(const [k,p] of Object.entries(catalog)){
 if(!k.startsWith('control_')&&(t==='prmt'||p.o==='012345'))plans[t+'_'+k]=p;
}
function make(key){
 const [tag,m,order,u]=key.split('_');
 const lines=src('six_'+m+'.cu').replace('#pragma unroll 64','#pragma unroll '+u).split('\n');
 const calls=lines.filter(z=>z.trimStart().startsWith('op(d['));
 A.equal(calls.length,18);
 let idx=0;
 const raw=lines.map(z=>z.trimStart().startsWith('op(d[')?calls[Number(order[idx++%6])]:z).join('\n');
 const ins={prmt:'prmt.b32 %0,%1,%1,0x7654;',xor:'lop3.b32 %0,%1,%1,%1,0x96;',mov:'mov.b32 %0, %1;'}[tag];
 const extra=[];
 for(const p of (m==='h'?['0']:['0','1'])){
   extra.push('    u dup'+p+'; asm volatile("'+ins+'" : "=r"(dup'+p+') : "r"(s'+p+'));');
 }
 const out=raw.replace('    if(n==1){',extra.join('\n')+'\n    if(n==1){')
   .replace(/(op\(d\[\d\],a([01])\[1\][^;\n]+),s\2,s\2\);/g,'$1,dup$2,s$2);');
 A.equal(out.split(',dup').length,m==='h'?7:10);
 return [raw,out]
}
function truth(){
 // Four different positive test bytes. None can equal any replicated sign.
 const x=[1,25,70,127];let n=0;
 for(let c=0;c<65536;c++){
   let ok=true,k=c;
   for(let i=0;i<4;i++,k>>>=4){
     const byte=x[k%4],dest=(k&8)?(byte>=128?255:0):byte;
     if(dest!==x[i])ok=false;
   }
   if(c===0x7654)A(ok);
   n+=Number(ok)
 }
 let m=0;
 for(let table=0;table<256;table++){
   let ok=true;
   for(let v=0;v<2;v++)if((table>>(v*4+v*2+v)&1)!==v)ok=false;
   if(table===0x96)A(ok);
   m+=Number(ok)
 }
 return [n,m]
}
function machine(key,d){
 const [tag,m]=key.split('_');
 const row=S.audit(key,d,plans[key]);
 const code=S.section(Buffer.from(d[1],'base64'));
 const asm=S.unpack(d[2],code);
 let ld=0,vectors=0,scales=new Set(),slots=[],past=false;
 for(const [i,line] of asm.entries()){
   if(line.startsWith('OMMA.'))past=true;
   if(line.startsWith('LDG.')){
      A(!past);ld++;
      if(line.includes('.128.'))vectors++;
      if(line.endsWith('+0x20]')&&line.startsWith('LDG.E.CONSTANT '))scales.add(line.split(/[\s,]+/)[1])
   }
   if(!(line.startsWith('PRMT ')||line.startsWith('LOP3.LUT ')&&line.includes('0x96,')))continue;
   A(!past);
   const [op,dst,a,...rest]=line.split(/[\s,]+/);
   A.notEqual(dst,a);A(scales.has(a));
   if(tag==='prmt')A.deepEqual([op,...rest],['PRMT','0x7654',a]);
   else{A.equal(tag,'xor');A.deepEqual([op,...rest],['LOP3.LUT',a,a,'0x96','!PT'])}
   slots.push([i,Number(dst.slice(1)),Number(a.slice(1))]);
   code.fill(0,i*16,(i+1)*16)
 }
 A.equal(vectors,7);
 return row.concat([ld,slots,H(code)])
}
function verify(q,dir){
 const base=S.read(path.join(__dirname,'six_study.json.gz')),old=base.details;
 A.equal(q.format,'six-scales-1');A.equal(q.gpu_runs,0);A.equal(q.passed,null);
 A.equal(q.work,5440*6*65536*32768);A.equal(q.outputs,5440*6*16*8);
 A.equal(q.base,H(enc(old)));A.equal(q.plan,H(enc(plans)));
 A.deepEqual(q.identities,truth());A.deepEqual(q.columns,base.columns.concat(['loads_before_loop','identity_slots','masked_text']));
 const keys=Object.keys(plans);A.equal(keys.length,552);A.deepEqual(keys.slice().sort(),Object.keys(q.details).sort());
 let batch={},families=new Map();
 for(const [i,k] of keys.entries()){
    if(dir){
       if(i%12===0){
          batch=S.read(path.join(dir,'batch-'+String(i).padStart(3,'0')+'.json.gz'));
          A.deepEqual(keys.slice(i,i+12).sort(),Object.keys(batch).sort())
       }
       A.deepEqual(machine(k,batch[k]),q.details[k],k)
    }
    const [tag,m,o,u]=k.split('_'),stem=[m,o,u].join('_'),r=q.details[k],ref=old[stem],n=m==='v'?2:1;
    const [plain,unit]=make(k);A.equal(H(plain),ref[0],k);A.equal(H(unit),r[0],k);
    if(tag==='prmt'&&o==='012345'&&u==='64')A.equal(unit,src('six_scale_'+m+'.cu'));
    A.equal(r.length,21);for(const j of [0,1,2,3,13,20])A.match(r[j],/^[a-f0-9]{64}$/);
    A.notEqual(r[1],ref[1]);A.deepEqual(r.slice(4,8),[n===1?62:64,0,0,0]);
    A.deepEqual(r.slice(4,8),ref.slice(4,8));A.equal(r[9],Number(u)*6);
    A.equal(r[10],2);A.equal(r[12],6);A.equal(r[18],11+n);
    const slots=r[19];A.equal(slots.length,tag==='mov'?0:n);
    A.equal(new Set(slots.flatMap(x=>x.slice(1))).size,slots.length*2);
    if(tag==='mov'){A.deepEqual(r.slice(3,18),ref.slice(3));A.equal(r[3],r[20])}
    else{
       A.equal(r[11],3);A.equal(r[14],0);A.deepEqual(r[15],[[6,r[9]]]);
       A.notEqual(r[13],ref[13]);A.equal(ref[14],n);
       if(tag==='xor'){
          const alt=q.details['prmt_'+stem];A.notEqual(r[3],alt[3]);A.deepEqual(r.slice(4),alt.slice(4))
       }
    }
    const name=tag+'_'+m;
    if(!families.has(name))families.set(name,[]);
    families.get(name).push(r)
 }
 const stats=[];
 for(const [label,list] of families){
    const size=list.map(x=>x[8]),count=j=>new Set(list.map(x=>x[j])).size;
    stats.push([...label.split('_'),list.length,count(2),count(13),Math.min(...size),Math.max(...size)])
 }
 A.deepEqual(q.summary,stats)
 const groups=[];
 for(const g of ['prmt_h','prmt_v'])for(const u of [16,32,64]){
    const units=families.get(g).filter(t=>t[9]===6*u),first=units[0];
    const distinct=j=>new Set(units.map(x=>x[j])).size;
    groups.push([g.slice(-1),u,units.length,distinct(2),distinct(13),first[4],first[14],first[15][0][0]])
 }
 A.deepEqual(q.groups,groups)
}
if(require.main===module){
 verify(S.read(path.join(__dirname,'six_scale.json.gz')),process.argv[2]);
 console.log('552 source reconstructions. No GPU trial.')
}
module.exports={make,machine,verify,truth};
