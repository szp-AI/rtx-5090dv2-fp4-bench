'use strict';
const fs=require('node:fs'),ok=require('node:assert/strict');
const m=require('./match102.cjs'),{load,best}=require('./check102.cjs');
if(process.argv[2]==='--pipe'){
 const cases=JSON.parse(fs.readFileSync(0,'utf8'));
 for(const [parts,v,unit,lo,hi,expected] of cases){
    const edges=[0,2,4,6],q=m.make(parts,edges,v,unit);
    ok.deepEqual(m.offsets(q).open_ns,[lo,hi]);
    ok.equal(lo<hi&&m.reverse(parts,edges,v,unit,lo,hi),expected);
 }
 ok.equal(cases.length,2128);
 console.log('Checked backward matching on',cases.length,'exhaustively labelled examples');
}else{
 let count=0;
 for(const kind of ['fp4','h16','h32','int8'])for(let i=0;i<3;i++){
    const {parts,edges,values}=load(kind,i);
    const unit=16384,d=m.make(parts,edges,values,unit);
    const {open_ns:[l,h]}=m.offsets(d);
    for(const [lo,hi] of [[l-1,h],[l,h+1],[l-1,l],[h,h+1]]){
        ok.equal(m.reverse(parts,edges,values,unit,lo,hi),false);count++;
    }
    for(let from of [0,1,edges.length-2])for(let value of [null,false,-1.5,Infinity]){
       const altered=edges.slice();altered[from]=value;
       ok.throws(()=>m.make(parts,altered,values,unit));count++;
    }
    for(let from of [0,1,values.length-1])for(let value of [null,true,-1,1.5,2**31]){
       const altered=values.slice();altered[from]=value;
       ok.throws(()=>m.make(parts,edges,altered,unit));count++;
    }
    for(let j of [0,parts.length-1]){
       const p=parts.slice();p[j]=[1,1];ok.throws(()=>m.make(p,edges,values,unit));count++;
    }
 }
 // Positive overlap with both outer bins is required. A whole fixed
 // interval exactly filling the middle bin cannot take both neighbors.
 ok.equal(best([0,100000,1100000,1200000],[107,5,13]).max[1],112);
 ok.equal(best([0,100000,1099999,1200000],[107,5,13]).max[1],125);
 console.log('Rejected invalid grids, marginal shifts and totals',count);
}