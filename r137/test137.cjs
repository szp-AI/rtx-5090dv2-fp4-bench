'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const {check,unfold,counts,build}=require('./check137.cjs')
const data=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(v=>JSON.parse(v))
const result=data.pop()
assert.deepEqual(result.slice(0,-1),['CPU synthetic cases',8,'rejected',138,'clock anomalies',5,'ranges',192,'modules'])
assert(result.at(-1)>=100)
const wanted=[[],['g31'],['g24'],[],[],[],['g31','g24'],[]]
assert.equal(data.length,wanted.length)
for(const [i,d] of data.entries())assert.deepEqual(check(d,'synthetic'),wanted[i])
const sample=data[1],v=sample.vectors
let failures=0
function edit(table,key,value,fn){
 const prior=table[key]
 table[key]=value
 try{assert.throws(fn);failures++} finally{table[key]=prior}
}
for(const r of [v[0],v[30],v[788],v[890],v.at(-1)]){
 for(const j of [1,2,5,7,10,11,12,13,14,15,16,17,18]){
   let n=r[j]+1
   if(j===7)n=r[8]+1
   if(j===10)n=30500001
   edit(r,j,n,()=>unfold(sample))
 }
}
for(let j=0;j<54;j++)edit(sample.setup.build[j],2,0,()=>build(sample.setup,v[0][4]))
for(let j=0;j<192;j++)edit(sample.counts[j>>4][j%16],2,2139095039,()=>counts(sample))
edit(sample.draws[12],1,1-sample.draws[12][1],()=>unfold(sample))
edit(sample.nomination[1],0,'g64',()=>unfold(sample))
edit(sample.computed.results,'qualified',[],()=>check(sample,'synthetic'))
edit(sample.computed.results.panels[0].measures.paired.g31,'batches_to_offset_all_setup',[1,1,1],()=>check(sample,'synthetic'))
edit(sample.computed,'duration_result',true,()=>check(sample,'synthetic'))
edit(sample.observed,'consistent',false,()=>check(sample,'synthetic'))
assert.throws(()=>check(sample,'local review'))
console.log(result.join(' '),'independent faults',failures,'synthetic only')
