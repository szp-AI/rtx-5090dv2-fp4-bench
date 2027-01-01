'use strict'
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict')
const home=path.dirname(__dirname),root=fs.existsSync(path.join(home,'r137'))?home:path.join(home,'release')
const v=require(path.join(root,'r137/check137.cjs'))
const {check,meter}=require('./check140.cjs')
const [graph,legacy,tiles,last]=fs.readFileSync(0,'utf8').trim().split(/\r?\n/).map(JSON.parse)
ok.deepEqual(last,['synthetic clocks',187])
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
console.log('Relative poll clocks, power, 8 simulated screens, rejected',n,'including the prior setup and gap examples')
