'use strict'
const ok=require('node:assert/strict'),lib=require('./compare141.cjs')
function tests(dir){
 const {d,expected}=lib.read(dir)
 const result=lib.compute(d)
 ok.deepEqual(result,expected.analysis)
 let failures=0
 function fail(obj,key,v){
    const old=obj[key]
    obj[key]=v
    try{ok.throws(()=>lib.compute(d));failures++}finally{obj[key]=old}
 }
 fail(d,'steps',[[1e8,0]]);fail(d,'steps',[[10e8,9e8]]);fail(d,'share',String((1n<<53n)-1n))
 for(const i of [0,1,127,1500,4500,-4,-1]){
   const p=d.energy.at(i)
   for(const [k,x] of [[0,-1],[1,p[2]+1],[2,p[3]+1],[3,p[1]-1],[4,p[4]-1e9],[5,-1],[6,400001],[7,399999],
                      [8,0],[9,1e8],[10,125],[11,-1],[12,-1],[13,-1],[14,-1]])fail(p,k,x)
 }
 const v=d.status.filter(x=>x[4])
 for(const i of [0,47,121,-1]){
   const r=v.at(i)
   for(const [j,y] of [[0,-1],[1,r[2]+1],[2,r[1]-1],[3,r[3]+1e9],[4,0],[5,-1],[6,-1],[7,-1],[8,1e15],[9,0],
                       [10,-1],[11,150],[12,999],[13,30000],[14,30000],[15,-1],[16,3]])fail(r,j,y)
 }
 for(const i of [0,1,60,-1]){
    fail(d.jobs.at(i),1,-1)
    fail(d.events.at(i),1,6)
    fail(d.tables.at(i),1,-1)
    fail(d.tables.at(i),2,-1)
 }
 ok.equal(failures,192)
 ok.deepEqual(lib.compute(d),result)
 const z=lib.axes([[40e7,39e7],[44e7,46e7]],100)
 ok.equal(z.at(100),99e9)
 for(const t of [39,40,45])ok.throws(()=>z.at(t))
 const intervals=[]
 for(let a=0;a<=6;a++)for(let b=a;b<=6;b++)intervals.push([a,b])
 for(const x of intervals)for(const y of intervals)for(const z of intervals){
    const ranges=[x,y,z],merged=lib.merge(ranges)
    for(let i=0;i<6;i++)ok.equal(merged.some(([a,b])=>a<=i&&i<b),ranges.some(([a,b])=>a<=i&&i<b))
 }
 console.log('Rejected',failures,'changes and three clock endpoints. Verified',intervals.length**3,'overlaps')
}
if(require.main===module)tests(__dirname)
module.exports=tests
