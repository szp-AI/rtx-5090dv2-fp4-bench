'use strict'
const a=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path')
const root=path.resolve(__dirname,fs.existsSync(path.join(__dirname,'../r144'))?'..':'../release')
function margins(row){
 // Use all pairs of upper bounds for event times in original chronological order.
 const m=Array.from({length:10},(_,i)=>Array.from({length:10},(_,j)=>i===j?0:Infinity))
 function cap(i,j,z){m[i][j]=Math.min(m[i][j],z)}
 function interval(i,j,v){cap(i,j,v+2000);cap(j,i,Math.min(0,2000-v))}
 const times=row.spans
 interval(0,9,row.event_ns)
 for(let lane=0;lane<4;lane++){
   const k=1+lane,z=5+lane,c=times[lane]
   interval(0,k,c[0]);interval(0,z,c[1]);interval(k,z,c[2]);interval(z,9,c[3])
 }
 cap(3,5,0);cap(4,7,0)
 if(!row.tag.startsWith('P/')){cap(2,5,0);cap(3,6,0)}
 for(let k=0;k<10;k++)for(let i=0;i<10;i++)for(let j=0;j<10;j++)cap(i,j,m[i][k]+m[k][j])
 a(m.every((v,j)=>v[j]===0))
 const t=row.end_ns
 a.equal(t-row.begin_ns,row.wall_ns)
 a.equal(t-row.submit_ns,row.inside_ns)
 return Array.from({length:5},(_,i)=>1000*(i?row.inside_ns:row.wall_ns)+999*m[9][i])
}
function verify(records){
 a.equal(records.length,610)
 const hash=crypto.createHash('sha256')
 let outer_margin_ps=Infinity,earliest_margin_ps=Infinity,first_tightest
 for(const [i,r] of records.entries()){
   const result=margins(r)
   a(result.every(x=>Number.isSafeInteger(x)&&x>=0),'post-submit interval')
   const buffer=Buffer.alloc(40)
   result.forEach((n,j)=>buffer.writeBigInt64LE(BigInt(n),j*8))
   hash.update(buffer)
   outer_margin_ps=Math.min(outer_margin_ps,result[0])
   for(let j=1;j<5;j++)if(result[j]<earliest_margin_ps){earliest_margin_ps=result[j];first_tightest=[i,j-1]}
 }
 return {packets:610,starts:2440,outer_margin_ps,earliest_margin_ps,first_tightest,digest:hash.digest('hex')}
}
if(require.main===module){
 const bench=require(root+'/r144/check144.cjs')
 a.equal(process.argv.length,3)
 const b=fs.readFileSync(path.join(process.argv[2],'dual144.json.gz'))
 const d=JSON.parse(require('node:zlib').gunzipSync(b))
 bench.replay(d)
 const source=crypto.createHash('sha256').update(b).digest('hex')
 a.deepEqual({source,inside:verify(d.rows)},JSON.parse(fs.readFileSync(0,'utf8')))
 console.log('All 2440 submit-side start bounds passed')
}
module.exports={verify,margins,root}
