'use strict'
// Read synthetic pilot + holdout records from stdin and recompute both.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const home=fs.existsSync(path.join(__dirname,'bound_screen.py'))?__dirname:path.resolve(__dirname,'../public')
const base=t=>require(path.join(home,t+'.cjs'))
const witness=base('bound_pair'),limits=base('pair_limits'),gate=base('rot_signal')
const reader=require('./rot_replay.cjs')
const decode=r=>Buffer.from(r.raw,'base64')
const unpack=r=>JSON.parse(z.gunzipSync(decode(r)))
function review(doc){
 a(doc.kind==='simulation'&&doc.device===null)
 a.deepEqual(Object.keys(doc.studies).sort(),['mosaic','six'])
 const totals={trials:0,changes:0,comparisons:0,bad_scope:0}
 for(const mode of ['six','mosaic']){
    const test=doc.studies[mode],first=test.pilot
    const pilot=unpack(first),src=decode(first)
    a.throws(()=>witness.verify(mode,src,first.summary,first.scope,false))
    witness.verify(mode,src,first.summary,first.scope,true)
    limits.check('scope',pilot,first.scope)
    const decision=gate.signal(mode,pilot.rows)
    a.deepEqual(decision,first.decision)
    const link=reader.binding(mode,decision,src,first.scope)
    a.deepEqual(link,test.link)
    const seen=[]
    for(const [key,r] of Object.entries(test.cases)){
       const raw=decode(r),d=unpack(r)
       const q=reader.review(raw,r.scope,link,true)
       a.deepEqual(q,r.summary)
       a.equal(q.qualification,null);a.equal(q.score.qualification,null)
       a.throws(()=>reader.review(raw,r.scope,link))
       const c=q.score.relative_counts
       const expected={null:0,gain:8,mixture:8,lag8:0,'lag8+16':8,one_side:4,one_input:0,alias:0}
       a.equal(c.matched,expected[key])
       if(key==='lag8'||key==='lag8+16')a.equal(c.raw,8)
       if(key==='one_input')a.equal(c.inputs,8)
       seen.push(key)
       totals.trials++
       totals.comparisons+=q.known.scored_jobs
       if(key!=='null')continue
       for(const [keys,value]of test.changes){
          const parent=keys.slice(0,-1).reduce((v,k)=>v[k],d),k=keys.at(-1)
          const old=parent[k]
          a.notDeepEqual(old,value)
          parent[k]=value
          a.throws(()=>reader.check(d,link,true))
          parent[k]=old
          totals.changes++
       }
       a.deepEqual(d,unpack(r))
       a.equal(test.negative,test.changes.length+11)
       a.throws(()=>reader.check({...d,rows:d.rows.slice(1)},link,true))
       a.throws(()=>reader.check({...d,rows:d.rows.slice().reverse()},link,true))
       a.throws(()=>reader.check({...d,extra:1},link,true))
       for(const [k,v]of Object.entries({schema:'invalid',mode:'other',kind:'observation',capture:'a'.repeat(64),
           plan:null,runner:{},checkpoints:r.scope.checkpoints.slice(1),target:r.scope.target.slice(1)})){
          a.throws(()=>reader.proof(d,q.capture,{...r.scope,[k]:v}));totals.bad_scope++
       }
    }
    a.deepEqual(seen.sort(),['alias','gain','lag8','lag8+16','mixture','null','one_input','one_side'])
 }
 return totals
}
if(require.main===module)console.log('CPU simulation, no credit',review(JSON.parse(fs.readFileSync(0,'utf8'))))
module.exports={review}
