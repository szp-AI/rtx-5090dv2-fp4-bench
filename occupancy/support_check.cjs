'use strict';
// Independent arithmetic check on stdin. Validate the complete screen with
// support.py first. This does not establish provenance or admit a candidate.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const clocks = ['wall_ns','event_ns','included_ns','inner_ns'];
const comparisons = ['pair0','pair1','repeat14'];
const hash = '5ef3312141dcbd200602cae8dd3f3389c1d387418af53b96542f03c5aa6a76cb';
const sum = a => a.reduce((t,v) => t+v,0);

function agreement(a, b) {
  assert(a.length === 8 && b.length === 8);
  const ns = [sum(a), sum(b)];
  const direction = Math.sign(ns[1]-ns[0]);
  const delta8_ns = b.map((v,i) => v-a[i]);
  const omit8 = a.map((_,k) => Math.sign(sum(b.filter((v,i)=>i!==k))-sum(a.filter((v,i)=>i!==k))));
  const unstable = !direction || omit8.some(x => x!==direction);
  return {ns,delta8_ns,direction,omit8,unstable};
}

function inspect({plan,rows,simulation}) {
  assert.equal(createHash('sha256').update(JSON.stringify(plan)).digest('hex'),hash);
  assert(typeof simulation === 'boolean' && (!simulation || rows!==null));
  if (rows!==null) {
    assert(Array.isArray(rows) && rows.length===plan.length);
    for (const [i,r] of rows.entries()) {
      assert.deepEqual([r.phase,r.index,r.side,r.pair,r.rotation,r.position,r.shared_bytes/1024],plan[i]);
      for (const x of [r.wall_ns,r.event_ns,r.inner_ns,r.checked_ns,r.include_start]) {
        assert(Number.isSafeInteger(x) && x>=0 && x<=120e9);
      }
      assert(r.checked_ns>r.include_start && r.wall_ns>=r.inner_ns && r.inner_ns>0 && r.event_ns>0);
    }
  }
  const layers=[], timing=rows===null?null:[];
  for (const index of [3,4]) for (const side of [0,1]) {
    const cells=[];
    for (const pair of [0,1]) {
      const kib=[14,pair===0?29:0];
      const run=kib.map(()=>Array(12).fill(0));
      // A maximum matching within identical prior strata is half the
      // total number of rows less half the sum of absolute imbalances.
      const counts=[new Map(),new Map()];
      const indices=kib.map(()=>Array.from({length:8},()=>[]));
      let total=0;
      for (let i=0;i<plan.length;i++) {
        const [phase,seed,rev,k,turn,,arm]=plan[i];
        if (phase!=='score'||seed!==index||rev!==side||k!==pair) continue;
        const cell=kib.indexOf(arm);
        indices[cell][turn].push(i);
        let j=i;
        while(j>0 && plan[j-1][6]===arm) --j;
        assert(i-j<12);
        run[cell][i-j]++;
        if (i<8) continue;
        ++total;
        let start=i;
        while (plan[start-1][0]==='score') --start;
        const prior=plan[i-8][6];
        for (const [m,key] of [prior,prior*16+i-start].entries()) {
          counts[m].set(key,(counts[m].get(key)??0)+(cell?1:-1));
        }
      }
      assert(indices.flat().every(a=>a.length===8));
      cells.push(indices);
      const [prior,prior_position]=counts.map(c=>(total-sum([...c.values()].map(Math.abs)))/2);
      layers.push({index,side,pair,kib,run,lag8:{prior,prior_position}});
    }
    if (rows===null) continue;
    const state={index,side,denominator_conflict:{}};
    for (const timer of [...clocks,'outside_ns']) {
      const sumByTurn=ids=>ids.map(a=>sum(a.map(i=>{
        const r=rows[i];
        if(timer==='outside_ns') return r.wall_ns-r.inner_ns;
        return timer==='included_ns'?r.checked_ns-r.include_start:r[timer];
      })));
      const [a,b,c,d]=cells.flat().map(sumByTurn);
      state[timer]={pair0:agreement(a,b),pair1:agreement(c,d),repeat14:agreement(a,c)};
    }
    state.inner_alert={};
    for (const key of comparisons) {
      const a=state.event_ns[key].direction;
      state.inner_alert[key]=a*state.wall_ns[key].direction===1 && a*state.inner_ns[key].direction<=0;
      state.denominator_conflict[key]=clocks.some(k=>state[k][key].direction!==state.wall_ns[key].direction);
    }
    timing.push(state);
  }
  const brief_inner_rows=rows===null?null:rows.flatMap((r,i)=>
    r.phase!=='layout' && r.inner_ns<1e6 ? [i]:[]);
  return {diagnostic:true,simulation,launches:plan.length,layers,timing,brief_inner_rows};
}
if (require.main===module) {
  try {
    console.log(JSON.stringify(inspect(JSON.parse(fs.readFileSync(0,'utf8')))));
  } catch {
    console.error('Invalid schedule or timing projection');
    process.exitCode=1;
  }
}
module.exports={inspect};
