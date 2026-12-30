'use strict';
const sw=require('./switch224.cjs'),A=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const q=JSON.parse(fs.readFileSync(path.join(__dirname,'switch224.json')));
sw.check(q);
const sample=(h,m)=>[1,h,1,0,56,55,400,m,2800,1010,0];
let checked=0;
for(let a=1;a<=9;a++)for(let b=1;b<=9;b++)for(let c=1;c<=9;c++){
 const x=sw.match([sample(a,13801),sample(b,13801),sample(1,14001)],[sample(c,13801)],0);
 A.equal(x.cells,1);A.equal(x.used,1);
 A.equal(x.min_tenths,c-Math.max(a,b));A.equal(x.max_tenths,c-Math.min(a,b));
 const [n,d]=x.mean.map(Number);A.equal(n*20,(2*c-a-b)*d);checked++;
}
console.log('Checked',checked,'three-observation cases');
if(process.argv[2]){
 const x=sw.parse(process.argv[2]);A.deepEqual(sw.study(x),q);
 const changes=[
   (p,v)=>v.unit=3,p=>p.reports[399][2]++,p=>p.reports[150][7]=14001,
   p=>p.version='2.22.7',p=>p.reports[0][0]=p.first-1,p=>p.outcomes.splice(p.outcomes.findIndex(t=>t[1]==='ok'),1),
   p=>p.reports[31][5]=0,p=>p.reports[89][1]=1111,p=>p.reports[211][6]=8,
   p=>p.reports[209][4]=0,p=>p.reports[300][8]=34,p=>p.reports[100][9]=167
 ];
 for(const f of changes){
   const v=structuredClone(x);f(v.parts.find(y=>y.version==='2.24.0'),v);
   let ok=false;try{A.deepEqual(sw.study(v),q);ok=true}catch(e){if(e.code!=='ERR_ASSERTION')throw e}
   A(!ok,'bad change accepted');
 }
 console.log('Caught',changes.length,'altered inputs')
}
