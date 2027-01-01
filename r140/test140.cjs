'use strict'
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict')
const home=path.dirname(__dirname),root=fs.existsSync(path.join(home,'r137'))?home:path.join(home,'release')
const v=require(path.join(root,'r137/check137.cjs'))
const {check,meter}=require('./check140.cjs')
const [graph,legacy,tiles,...edges]=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(JSON.parse)
ok.deepEqual(edges.pop(),['synthetic clocks',191])
ok.equal(edges.length,3)
let n=0
const verify=x=>check(x,'synthetic')
function reject(go){ok.throws(go);n++}
function flip(dest,k,value,go){
 const old=dest[k]
 try{dest[k]=value;reject(go)}finally{dest[k]=old}
}
for(const z of [graph,legacy,tiles]){
 const all=verify(z)
 ok.deepEqual(all.map(v=>v[0]),({137:[137],134:[106,'trial',113],139:[96,83,'matched','drawn']})[z.family])
 ok(all.every(v=>v[3]===(z.family!==134)))
 for(const item of z.meters){
    const o=item.observation,x=()=>meter(o,z.family===137?z.legacy.setup:null)
    for(const i of [0,1,11,12,14,30,-2,-1]){
       const a=o.polls.at(i)
       for(const [j,bad] of [[0,0],[1,a[2]+1],[2,a[3]+1],[3,a[0]-1],[4,-1],[5,0],[6,399],[7,401],
           [8,63],[9,101],[10,100000],[11,232],[12,35],[13,.5],[14,-1],[15,1]])flip(a,j,bad,x)
    }
    for(const i of [0,12,13,14,66,543,-3,-2,-1]){
       const cp=o.checkpoints.at(i)
       flip(cp,0,0,x);flip(cp,1,cp[1]===-1?13:-1,x)
    }
    for(const i of [0,24,39,256,958,-1]){
       const a=o.rows.at(i)
       flip(a,0,0,x);flip(a,1,a[2],x);flip(a,3,a[2],x);flip(a,4,30500001,x)
    }
    flip(o,'end',o.polls.at(-1)[3],x)
    flip(o,'polls',o.polls.slice(1),x)
    flip(o,'rows',o.rows.slice(1),x)
    flip(item.summary,'gap_ns',1,()=>verify(z))
    flip(item.summary.electrical,'bracket_mJ',0,()=>verify(z))
 }
 reject(()=>check(z,'local review'))
}
// Demonstrate both legacy counterexamples on generated inputs. Neither uses a device trace.
const a=structuredClone(graph),b=structuredClone(graph)
const early=a.legacy,gap=b.legacy
const batches=x=>x.computed.results.panels[0].measures.paired.g31.batches_to_offset_all_setup
ok.deepEqual(batches(early),[3,3,3])
early.setup.start=11800000000
early.computed.setup=v.build(early.setup,early.vectors[0][4]);for (const p of early.computed.results.panels) for(const pair of Object.values(p.measures.paired))pair.batches_to_offset_all_setup=pair.saving_ns.map(x=>x>0?1+Math.floor(early.computed.setup.total_ns/x):null);
ok.deepEqual(batches(early),[6,6,6])
ok.deepEqual(v.check(early,'synthetic'),['g31'])
reject(()=>verify(a))
gap.observed.gap_ns=1
b.meters[0].summary.gap_ns=1
ok.deepEqual(v.check(gap,'synthetic'),['g31'])
reject(()=>verify(b))
const sample=graph.meters[0].observation,setup=graph.legacy.setup
flip(setup,'start',sample.polls[11][3],()=>meter(sample,setup))
flip(setup,'end',sample.polls[12][0],()=>meter(sample,setup))
// These full graph exports differ by just 1 ns at the power coverage cutoff.
for(const [i,bundle] of edges.entries()){
 const d=bundle.legacy,s=bundle.meters[0].summary
 ok.equal(s.gap_ns,999998999+i)
 ok.equal(s.electrical.power_gap_ns,999999999+i)
 ok.equal(s.electrical.consistent,i===2?null:true)
 ok.equal(s.electrical.enough_coverage,i<2)
 ok.deepEqual(d.computed.results.qualified,i<2?['g31']:[])
 ok.deepEqual(verify(bundle),[[137,280,999998999+i,i<2]])
 ok.equal(d.observed.consistent,i===2?null:true)
 flip(d.observed,'consistent',false,()=>verify(bundle))
 flip(d.observed,'enough_coverage',i===2,()=>verify(bundle))
 flip(s.electrical,'consistent',i===2?true:null,()=>verify(bundle))
 flip(s.electrical,'power_gap_ns',1000000003,()=>verify(bundle))
}
const miss=edges[2].legacy
ok.throws(()=>v.check(miss,'synthetic'))
flip(miss.computed.results,'qualified',['g31'],()=>verify(edges[2]))
flip(miss.computed,'timing_usable',true,()=>verify(edges[2]))
// Reduce all 54 build intervals to the upload tick. Reprice every panel.
for(const delta of [0,1]){
 const z=structuredClone(graph),d=z.legacy,u=d.setup
 u.start=u.upload-delta
 for(const rec of u.build)rec.fill(u.upload,3)
 const cost=d.computed.setup=v.build(u,d.vectors[0][4])
 for(const r of d.computed.results.panels)for(const x of Object.values(r.measures.paired))
    x.batches_to_offset_all_setup=x.saving_ns.map(n=>n>0?1+Math.floor(cost.total_ns/n):null)
 ok.equal(cost.creation_ns,delta)
 ok.equal(cost.total_ns,10000000+delta)
 ok.deepEqual(batches(d),[1,1,1])
 ok.deepEqual(v.check(d,'synthetic'),['g31'])
 if(delta)ok.deepEqual(verify(z),[[137,280,250001010,true]])
 else reject(()=>verify(z))
}
const old=structuredClone(graph)
old.source={"base140.py":"05f7b1df6d24c7c9c7f4af12d67693faa897c0f33913e4086ae0c744dd70d471","check140.cjs":"3855a663ca84c5571daad7c73d25ceb531d49b39ceb7a47c811f8ed0e64b5e79","meter140.py":"aff16dee5e0dca8ddbb7232e4d5f16210594d76ecafad11f8895a4a7190b6146","view140.py":"3b9afe1c6b85c06b2f8d02b058b9bd6a6955078f761d4e4a7d288e9ef0c70de2"}
ok.deepEqual(verify(old),verify(graph))
flip(old.source,'meter140.py',graph.source['meter140.py'],()=>verify(old))
flip(old.source,'check140.cjs',graph.source['check140.cjs'],()=>verify(old))
ok.equal(n,1424)
console.log('Relative polls, 8 simulated screens and 3 coverage boundaries, rejected',n,'no duration result')
