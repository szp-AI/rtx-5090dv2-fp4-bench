'use strict';
// Read the proposed order on stdin. Independently enumerate strings in pairs,
// test each stratum directly, and reconstruct timing thresholds by bisection.
const fs = require('node:fs'), path = require('node:path');
const assert = require('node:assert/strict');
const raw = fs.readFileSync(path.join(process.argv[2], 'r63', 'targets24.json'));
const target_sha256 = require('node:crypto').createHash('sha256').update(raw).digest('hex');
assert.equal(target_sha256,'31d897df10d51d44575144ae09bc6f0e20344371381ab2e694f257fc07dfad88');
const {arms, schedule:old} = JSON.parse(raw);
const {offline, schedule:plan} = JSON.parse(fs.readFileSync(0,'utf8'));
assert.equal(offline,true);
const summary = JSON.parse(fs.readFileSync(path.join(__dirname,'summary.json')));
const unique = a => new Set(a).size;
const tail = s => s.slice(3);
function cost(a,b) {
  let difference = 0;
  for (const s of [a,b]) for(let j=0;j<8;j++)
    difference += (s[j+3]==='1'?1:-1)*j;
  return Math.abs(difference)/2;
}
function four(s) {
  return Array.from({length:8}, (_,i)=>s.slice(i,i+4));
}
function geometry(rows) {
  assert.equal(rows.length,254);
  assert.deepEqual(rows.slice(0,78),old.slice(0,78));
  const byInput = new Map(), grid = [[],[]];
  for (let g=0;g<16;g++) {
    const [,id,d] = old[78+g*10];
    let s='';
    for(let j=0;j<11;j++){
      const row=rows[78+11*g+j];
      assert(['q0','pick'].includes(row[3]));
      assert.deepEqual(row,[j<3?'prime':'holdout',id,d,row[3],4]);
      s+=row[3]==='q0'?'0':'1';
    }
    assert.equal(tail(s).split('1').length,5);
    if(!byInput.has(id))byInput.set(id,[]);
    const pair=byInput.get(id);
    assert.equal(pair[d],undefined);
    pair[d]=s;
    grid[d].push(four(s));
  }
  assert.equal(byInput.size,8);
  const costs=[];
  for(const [a,b] of byInput.values()) {
    assert.equal(unique([...four(a),...four(b)]),16);
    costs.push(cost(a,b));
  }
  for(let j=0;j<8;j++){
    assert.equal(unique(grid.flat().map(z=>z[j])),16);
    for(const side of grid){
      assert.equal(unique(side.map(z=>z[j].slice(1))),8);
      if(j%2===0)assert.equal(unique(side.flatMap(z=>z.slice(j,j+2))),16);
    }
  }
  return Math.max(...costs);
}
function exhaustive(max_D) {
  let input_pairs=0, reversed_tails=0, strictly_better_pairs=0;
  const suffix_counts={}, candidates=[], reachable=new Set();
  for(let i=0;i<2048;i++){
    const s=i.toString(2).padStart(11,'0');
    if(tail(s).split('1').length===5)candidates.push(s);
  }
  assert.equal(candidates.length,560);
  for(const a of candidates) for(const b of candidates) {
    const x=four(a), y=four(b);
    if(unique([...x,...y])!==16)continue;
    input_pairs++;
    if(tail(a)===Array.from(tail(b)).reverse().join(''))reversed_tails++;
    const h=[x,y].map(seq=>unique(seq.map(w=>w.substring(1)))).join('');
    suffix_counts[h]=(suffix_counts[h]||0)+1;
    if(cost(a,b)>=max_D)continue;
    strictly_better_pairs++;
    [x,y].forEach((side,d)=>side.forEach((w,j)=>{
      reachable.add('s'+d+j+w.slice(-3));
      reachable.add('p'+j+w);
      reachable.add('a'+d+(j>>1)+w);
    }));
  }
  assert(reachable.size<384);
  return {input_pairs,reversed_tails,suffix_counts,max_D,strictly_better_pairs,
          reachable_slots:reachable.size,covered_slots:384};
}
function describe(rows) {
  const launches=rows.reduce((n,r)=>n+r[4],0);
  const scored=rows.filter(r=>r[0]==='holdout').reduce((n,r)=>n+r[4],0);
  const sides=[0,1].map(d=>{
    const hits=[0,0],support=[new Set(),new Set()],counts=[0,0],recent=[];
    for(const [phase,,side,name] of rows){
      if(phase==='holdout' && side===d){
        const arm=Number(name==='pick');
        if(recent[0]===256)hits[arm]++;
        if((counts[0]+counts[1]) % 8)support[arm].add(recent.join('/'));
        counts[arm]++;
      }
      recent.push(arms[name==='pick'?'xv32O1':name].nt);
      if(recent.length>3)recent.shift();
    }
    assert.deepEqual(counts,[32,32]);
    const total=(ns,delay)=>hits.map(n=>ns*32+n*delay);
    function clears(delay){
      const [a,b]=total(124000000,delay);
      return BigInt(a)*25000n>BigInt(b)*25561n;
    }
    let lo=0,hi=124000000,first_wall_ns=null;
    if(clears(hi)){
      while(hi>lo+1){
        const mid=(lo+hi)>>1;
        if(clears(mid))hi=mid;else lo=mid;
      }
      first_wall_ns=hi;
    }else assert.equal(hits[0],hits[1]);
    const ratios_10ms=[124000000,123999000].map(ns=>{
      const [base,pick]=total(ns,10000000);
      return Number((base/pick).toFixed(10));
    });
    return {hits_q0_pick:hits,first_wall_ns,ratios_10ms,
      histories_with_both_after_first:[...support[0]].filter(s=>support[1].has(s)).length};
  });
  return {batches:rows.length,launches,words:launches*510*128*64,scored,sides};
}
for(const [name,arm] of Object.entries(arms))assert.equal(arm.nt,name==='q0'?128:256);
const search=exhaustive(geometry(plan));
assert.deepEqual({offline,target_sha256,search,original:describe(old),proposal:describe(plan)},summary);
// Compute synthetic holdout times without calling the Python generator.
const replay=JSON.parse(fs.readFileSync(path.join(__dirname,'replay.json')));
assert.equal(replay.synthetic,true);
assert.equal(replay.device_run,false);
assert.equal(replay.qualification,null);
assert.equal(replay.cases.length,7);
for(const test of replay.cases) {
  let signal=false;
  for(const timer of ['wall_ns','event_ns'])for(const d of [0,1]){
    const groups=[[[],[]],[[],[]]];
    for(let i=80;i<old.length;i++){
      const [phase,,side,tag]=old[i];
      if(phase!=='holdout'||side!==d)continue;
      const slow=test.lag && old[i-test.lag][3]!=='q0';
      const ns=124000000+(slow?test.delay_ms*1e6:0)-(timer==='event_ns'?1000:0);
      groups[Number(tag==='pick')][Number(old[i-3][3]!=='q0')].push(ns);
    }
    const sum=a=>a.reduce((s,x)=>s+x,0);
    const [q,p]=groups.map(g=>BigInt(sum(g.flat())));
    const gain=q*25000n>p*25561n;
    assert.equal(test.relative[timer][d],gain);
    signal ||= gain;
    if(test.lag===3){
      const [a,b]=groups.map(g=>sum(g.map(cell=>sum(cell)/cell.length)));
      assert.equal(test.equal_weight_ratio[timer][d],a/b);
      assert.equal(a,b);
    }
  }
  assert.equal(test.signal,signal);
}
for(let i=78;i<254;i++){
  const prior=plan[i][3];
  plan[i][3]=prior==='q0'?'pick':'q0';
  assert.throws(()=>geometry(plan),assert.AssertionError);
  plan[i][3]=prior;
}
console.log('Checked 313600 ordered pairs, both summaries and 176 single-bit rejections. Offline only.');
