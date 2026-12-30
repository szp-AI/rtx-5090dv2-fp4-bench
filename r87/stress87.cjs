'use strict';
const fs=require('node:fs'),path=require('node:path'),a=require('node:assert/strict');
const m=require('./score87.cjs');
const report=JSON.parse(fs.readFileSync(path.join(__dirname,'stress87.json')));
const names=m.spec.controls.concat(m.spec.targets),slots=Array.from({length:64},(_,i)=>i);
function square(i,caseName){
  const arms=slots.map(k=>(m.seq[k%8]+(k>>3))&7);
  return slots.map(k=>{
    const r=k>>3,c=k&7,left=arms[(k+62)%64],right=arms[(k+63)%64];
    let ns=30500000+3700*i+30000*c-17000*r;
    ns+=7600*((left*19+247*right+i*left*right+113)%241-120);
    if(arms[k]===5){
      if(caseName==='signal'||(caseName==='four'&&i<4))ns-=900000;
      if(caseName==='miss')ns-=649999;
      if(caseName==='edge')ns-=650000;
      if(caseName==='clock')ns-=1000000;
    }
    if(caseName==='two'&&k===2)ns+=10000000;
    if(caseName==='two'&&k===61)ns-=18000000;
    return {tag:names[arms[k]],phase:'plain',slot:k,index:i+3,
      wall_ns:ns+(caseName==='clock'&&arms[k]===5?1000000:0),event_ns:ns-20000,inside_ns:ns-10000};
  });
}
function rejection(){
   const rows=square(0,'neutral');
   for(const v of [0,1.7,Number.NaN,2000000000,-9]){
      const altered=structuredClone(rows);altered[13].inside_ns=v;
      a.throws(()=>m.block(altered));
   }
   for(const [key,value] of [['index',9],['phase','profiled'],['slot',16],['tag','m4l']]){
      const altered=structuredClone(rows);altered[13][key]=value;
      a.throws(()=>m.block(altered));
   }
   return 9;
}
function run(){
  const cases=['neutral','signal','two','four','miss','edge','clock'];
  const expected=JSON.parse(fs.readFileSync(0,'ascii'));
  a.deepEqual(report.examples,cases);a.equal(expected.length,cases.length);
  for(const [i,tag] of cases.entries()){
     const r=m.check([0,1,2,3,4,5].flatMap(j=>square(j,tag)));
     a.deepEqual(r,expected[i]);a.deepEqual(report.corrected[i],r.eligible);
     a.deepEqual(r.eligible,[1,5].includes(i)?['m4l']:[]);
  }
  console.log('Cross-checked',cases.length,'full timing fixtures and',rejection(),'rejected cases');
}
run();
