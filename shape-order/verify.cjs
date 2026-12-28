'use strict';
// node verify.cjs schedule.json    (use - for stdin)
// Independent CPU replay. All timing examples below are synthetic integer ms.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {createHash} = require('node:crypto');
const all = ['q0', 'r4', 's4', 'r2', 's2', 'r8', 's8'];
const tags = all.slice(1);
const pattern = [0, 1, 5, 5, 2, 1, 3];
const n = 1454;
const main = x => x.input >= 3;
const pair = (a,b) => 7*all.indexOf(a) + all.indexOf(b);
const span = k => Array.from({length:k}, (_,i) => i);
const allPairs = span(49);
const histogram = items => {
  const counts = new Map();
  for (const x of items) counts.set(x, (counts.get(x) || 0)+1);
  return counts;
};
const same = (actual, expected) => assert.deepEqual(histogram(actual), histogram(expected));

// Decode absolute row number directly. The reverse order is a single
// reflection of the 42 score positions within a stratum.
function at(j, rotate=true) {
  if (j<14) return [j<7?'layout':'warm', +(j>=7), -1, all[j%7], 1];
  const layer = Math.floor((j-14)/90), offset = (j-14)%90;
  const side = +(layer>=8), i = side ? 16-layer : layer+1;
  const line = Math.floor(offset/15), col = offset%15;
  function score(k) {
    const pos = side ? 41-k : k;
    const turn = rotate ? i-3 : 0;
    return tags[(pattern[pos%7] + Math.floor(pos/7) + turn + 6)%6];
  }
  const k = 7*line + Math.floor((col-1)/2);
  if (!col) return ['prime', i, side, 'q0', 1];
  if (!(col%2)) return ['score', i, side, score(k), 1];
  const prev = col===1 ? 'q0' : score(k-1);
  return ['lead', i, side, all[(all.indexOf(prev)+i+5)%7], 1];
}

function scores(rows) {
  const result = [];
  rows.forEach(([phase,input,side,tag],j) => {
    if (phase!=='score') return;
    const [x,y] = [rows[j-2], rows[j-1]];
    for (const r of [x,y]) assert.deepEqual(r.slice(1,3),[input,side]);
    assert.equal(y[0], 'lead');
    assert.equal(x[0], (j-14)%15===2 ? 'prime' : 'score');
    result.push({j,input,side,tag,pos:(j-14)%90,third:rows[j-3][3],
      older:x[3], newer:y[3], history:pair(x[3],y[3])});
  });
  return result;
}

function marginal(layer) {
  for (const tag of tags) {
    const hits = layer.filter(x=>x.tag===tag);
    same(hits.map(x=>x.pos%15), [2,4,6,8,10,12,14]);
    for (const key of ['older','newer']) same(hits.map(x=>x[key]),all);
  }
}

function totals(rows,cost) {
  const ms = Object.fromEntries(tags.map(t=>[t,0]));
  for (const x of rows) ms[x.tag] += cost(x);
  assert.ok(Object.values(ms).every(Number.isSafeInteger));
  return ms;
}

function penalties(layer) {
  for (const p of allPairs) {
    const sums = totals(layer, x=>30 + 8*Number(x.history===p));
    assert.equal(new Set(Object.values(sums)).size,1,'unequal ordered history exposure');
    assert.ok([210,218].includes(sums.r2));
  }
}

function verify(rows) {
  assert.ok(Array.isArray(rows) && rows.length===n,'batch count');
  rows.forEach((row,j)=>assert.deepEqual(row,at(j),'physical batch '+j));
  same(rows.map(r=>r[0]), ['layout','warm','prime','lead','score'].flatMap(
    (p,i)=>Array([7,7,96,672,672][i]).fill(p)));
  const result = scores(rows);
  assert.equal(result.length,672);
  const mirror = result.map(x=>[x.input,x.tag]);
  assert.deepEqual(mirror, mirror.slice().reverse());
  for (const side of [0,1]) {
    const half = result.filter(x=>x.side===side);
    for (let i=1;i<=8;i++) {
      const layer = half.filter(x=>x.input===i);
      marginal(layer);
      penalties(layer);
      const histories = span(7).map(a=>7*a+(a+i+5)%7);
      for (const tag of tags) same(layer.filter(x=>x.tag===tag).map(x=>x.history),histories);
    }
    // Six held-out inputs rotate every local score slot through all six arms.
    const held = half.filter(main);
    for (const pos of new Set(held.map(x=>x.pos))) same(held.filter(x=>x.pos===pos).map(x=>x.tag),tags);
    assert.equal(new Set(held.map(x=>x.pos)).size,42);
    for (const tag of tags) {
      const cells = half.filter(x=>x.tag===tag);
      same(cells.filter(x=>x.input>=2).map(x=>x.history),allPairs);
      same(cells.filter(main).map(x=>x.history),allPairs.filter(p=>p%8!==0));
      same(cells.filter(x=>x.input===2).map(x=>x.history),allPairs.filter(p=>p%8===0));
    }
  }
  return result;
}

function negative(rows,result) {
  let rejected=0;
  for (const change of [
    r=>r.pop(), r=>r.push(r[0]), r=>r[0][4]=true, r=>r[7][1]=0,
    r=>r[14][3]='r4', r=>r[15][3]='q0', r=>r[16][0]='lead',
    r=>r[734][2]=0, r=>r[735][1]=7, r=>r[1453][3]='q0',
    r=>r[16].push(null), r=>r.splice(14,90,...r.slice(104,194))
  ]) {
    const copy = rows.map(r=>r.slice());
    change(copy);
    assert.throws(()=>verify(copy),assert.AssertionError);
    rejected++;
  }
  // Exchanging two leads for one tag keeps both marginals and positions.
  const copy = rows.map(r=>r.slice());
  const [a,b] = result.filter(x=>x.input===3 && x.side===0 && x.tag==='r2').map(x=>x.j-1);
  [copy[a],copy[b]] = [copy[b],copy[a]];
  const broken = scores(copy).filter(x=>x.input===3 && x.side===0);
  marginal(broken);
  assert.throws(()=>penalties(broken),assert.AssertionError);
  assert.throws(()=>verify(copy),assert.AssertionError);
  return rejected+1;
}

function examples(result) {
  // Keep the same lead construction, remove only the per-input row rotation.
  const fixed = scores(span(n).map(j=>at(j,false)));
  const pairMs = (rows,cost) => {
    const t=totals(rows,cost);
    return [t.r2,t.s2];
  };
  const periodic = x=>30+2*(x.j%9);
  const fixedMain=pairMs(fixed.filter(main),periodic);
  const turnedMain=pairMs(result.filter(main),periodic);
  for (const side of [0,1]) {
    for (let i=1;i<=8;i++) {
      const [a,b]=pairMs(fixed.filter(x=>x.side===side && x.input===i),periodic);
      assert.ok(a>b);
    }
    const ms=totals(result.filter(x=>main(x) && x.side===side),periodic);
    assert.equal(new Set(Object.values(ms)).size,1);
  }
  const input1=pairMs(result.filter(x=>x.input===1),periodic);
  const input2=pairMs(result.filter(x=>x.input===2),periodic);
  const thirdMain=pairMs(result.filter(main),x=>30+8*Number(x.third==='r8'));
  assert.deepEqual([fixedMain,turnedMain,input1,input2,thirdMain],
    [[3228,3120],[3192,3192],[538,538],[520,538],[2640,2608]]);
  return {order:['r2','s2'],period9_ms:{fixedMain,turnedMain,input1,input2},lag3_r8_ms:thirdMain};
}

if (require.main===module) {
  assert.equal(process.argv.length,3,'node verify.cjs schedule.json');
  const bytes=fs.readFileSync(process.argv[2]==='-' ? 0 : process.argv[2]);
  const text=bytes.toString(bytes[0]===255 && bytes[1]===254 ? 'utf16le' : 'utf8');
  const rows=JSON.parse(text.replace(/^\uFEFF/,''));
  const result=verify(rows);
  console.log(JSON.stringify({scope:'CPU schedule only',qualification:null,
    schedule:createHash('sha256').update(JSON.stringify(rows)).digest('hex'),
    batches:rows.length,scores:result.length,checkpoints:2*rows.length+15,
    words:rows.length*4177920,penalty_cases:49*16,rejected:negative(rows,result),
    synthetic:examples(result)}));
}
