'use strict'
const fs=require('node:fs'),path=require('node:path'),A=require('node:assert/strict')
const {duration,ask,verify,build}=require('./pm_bands.cjs')
function tiny(){
 const bits=[]
 for(let wi=0;wi<8;wi++)for(let ni=1;ni<27;ni++){
    const x=[0,1,2].map(i=>[1+(wi>>(2-i)&1),Math.floor(ni/3**(2-i))%3])
    x.push([11,0])
    const sets=[0,1,2,3].map(k=>duration(x,k>1,k%2,3,2))
    for(let d=1;d<=37;d++){
       let flag=0
       for(let n=0;n<4;n++){
          if(sets[n].some(([a,b])=>d>=2*a+(n%2)&&d<=2*b))flag|=1<<n
       }
       if(d%4===0){
          const v=ask(x,d/4,3,2)
          A.equal(v.begin[0]>=v.k,!!(flag&1))
          A.equal(v.begin[1]>=v.k,!!(flag&2))
          A.equal(v.free_max>=v.k,!!(flag&8))
       }
       bits.push(flag)
    }
 }
 A.equal(bits.length,7696)
 A.equal(require('node:crypto').createHash('sha256').update(Buffer.from(bits)).digest('hex'),
        '9f4c7fe232f032e823f99e7433a84d614a8b4c2639ecb37888d33738672da63f')
 return bits.length
}
function corrupt(dir) {
 const q=JSON.parse(fs.readFileSync(path.join(__dirname,'pm_bands.json')))
 verify(q,dir)
 const actual=build(dir)
 let count=0
 function edit(obj,key){
    const saved=obj[key]
    obj[key]=typeof saved==='number'?saved+1:true
    A.throws(()=>A.deepEqual(q,actual))
    obj[key]=saved
    count++
 }
 for(const r of q.records){
    for(const k of ['first_outer','first_certain','free_outer','free_certain']) edit(r[k].at(-1),1)
    for(const v of r.queries) {
      edit(v.first,2)
      edit(v,'free_max')
      edit(v.begin,0)
    }
 }
 edit(q,'device')
 edit(q,'qualified')
 edit(q.gap,2)
 edit(q.edge,'inside_at_least')
 edit(q.edge,'outside_at_most')
 edit(q.edge.certainly_outside,0)
 A.deepEqual(q,actual)
 return count
}
if(require.main===module)console.log('Quarter lattice',tiny(),'altered cells',corrupt(process.argv[2]))
module.exports={tiny,corrupt}
