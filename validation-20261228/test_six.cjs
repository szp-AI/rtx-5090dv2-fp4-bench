'use strict';
const fs=require('node:fs'),path=require('node:path'),s=require('./six_study.cjs'),a=require('node:assert/strict');
const cmp=require('./six_compare.cjs'),H=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const base=s.read(path.join(__dirname,'six_study.json.gz')),alt=s.read(path.join(__dirname,'six_compare.json.gz'));
s.run(base);cmp.test(alt,base);
const plans=s.plans();
let total=0;
for(const tag of 'hv'){
 const key=tag+'_012345_64',f=fs.readFileSync(path.join(__dirname,'six_'+tag+'.cu'),'ascii');
 a.equal(H(f),base.details[key][0]);
 const offset=f.indexOf('extern "C"');
 a(offset>0&&f.includes('%%ctaid.x')&&f.includes('%%tid.x')&&f.includes('174080u'));
 const cmds=f.match(/op\(d\[\d\],a\d\[\d\],b\d\[\d\],m\d\[\d\],s\d,s\d\);/g);
 a.equal(cmds.length,18);a.deepEqual(cmds.slice(0,6),cmds.slice(6,12));a.deepEqual(cmds.slice(0,6),cmds.slice(12));
 for(const [k,p] of Object.entries(plans)){
   if(p.m!==tag||k.startsWith('control_'))continue;
   let i=0;
   const source=f.replace(/op\(d\[\d\],a\d\[\d\],b\d\[\d\],m\d\[\d\],s\d,s\d\);/g,()=>cmds[Number(p.o[i++%6])])
     .replace('#pragma unroll 64','#pragma unroll '+p.u);
   a.equal(H(source),base.details[k][0]);a.equal(H(source),alt.details[k][0]);total++;
 }
}
a.equal(total,540);
console.log('Checked 540 source permutations against both assembler settings');
if(process.argv[2]){
 const d=s.read(path.join(process.argv[2],'batch-036.json.gz')),k='h_012345_64',v=d[k];
 a.deepEqual(s.audit(k,v,plans[k]),base.details[k]);
 for(const f of [
   r=>r[0].loop.end+=16,r=>r[0].loop.mma--,r=>r[0].loop.destinations.pop(),
   r=>r[0].text='no',r=>r[1]=r[1].slice(40),r=>r[0].plan.u=1,
   r=>r[2]=r[2].replace('/*0000*/','/*0010*/'),r=>r[2]=r[2].replace('Function : orbit','Function : wrong'),
   r=>r[2]=r[2].replace('/* 0x','/* 0xff'),r=>r[2]=r[2].replace('0x10000, UPT','0x12000, UPT')
 ]){
   const u=structuredClone(v);f(u);a.notDeepEqual(u,v);a.throws(()=>s.audit(k,u,plans[k]))
 }
 console.log('Rejected 10 modified cache entries')
}
