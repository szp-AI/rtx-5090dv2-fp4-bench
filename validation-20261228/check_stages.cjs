'use strict';
// Independent comparison of raw monitor spans and matched FP4 group sums.
// Run only alongside the full fp4_trial.audit(), never as a substitute.
const z=require('node:zlib'),fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const ops=70093866270720n;
function study(folder){
  const read=name=>fs.readFileSync(path.join(folder,name));
  const result=JSON.parse(read('result.json')),out=[];
  const close=(x,y)=>assert(Number.isFinite(x)&&Math.abs(x-y)<1e-8);
  const extended=Object.hasOwn(result.screen.telemetry,'entry_gap_ns');
  for(const phase of ['screen','r61','eight','scale']){
    const doc=JSON.parse(z.gunzipSync(read(phase+'.json.gz'))),r=result[phase];
    assert.equal(doc.phase,phase);
    assert(doc.complete===true&&doc.seen===true&&doc.final_check===true&&doc.after_release===true);
    assert.equal(doc.rows.length,phase==='screen'?308:164);
    let launches=0;
    for(const x of doc.rows){
      assert(x.boundaries===true&&x.errors===0&&x.words===4177920*x.count);
      assert(x.wall_ns===x.end_ns-x.begin_ns&&x.event_ns>0&&x.wall_ns>0);
      launches+=x.count;
    }
    assert.equal(launches,r.launches);
    const active=doc.rows.filter(x=>x.phase===(phase==='screen'?'screen':'paired'));
    const first=active[0].include_start,last=active.at(-1).checked_ns;
    const m=doc.samples.slice(doc.samples.findLastIndex(s=>s.sample_ns<=first),
      1+doc.samples.findIndex(s=>s.start_ns>=last));
    assert.equal(m.length,r.telemetry.n);
    const span=(x,y)=>Math.max(...m.slice(1).map((s,i)=>s[y]-m[i][x]));
    const g=[span('start_ns','start_ns'),span('e0_ns','e1_ns'),
             span('e1_ns','sample_ns'),span('start_ns','sample_ns')];
    const keys=['entry_gap_ns','energy_gap_bound_ns','power_gap_bound_ns','sample_gap_bound_ns'];
    keys.forEach((k,i)=>assert.equal(r.telemetry[k],extended?g[i]:undefined));
    assert.equal(r.telemetry.max_gap_ns,extended?Math.max(...g):g[0]);
    assert(g[3]<=1e9 && m.length>=4 && m.at(-2).delta_mJ>m[1].delta_mJ);
    const v={phase,launches,gaps_verified:extended?4:1};
    if(phase!=='screen'){
      const pick=doc.pick;
      assert.equal(pick,r.paired.challenger);
      const rows=active.filter((x,j)=>{
        const side=Number(j>=80),k=Math.floor(j/10),b=side?15-k:k;
        const p=j%10-2,bit=Number((side?'11101000':'00010111')[(8+b+p)%8]);
        assert.deepEqual([x.count,x.index,x.side,x.tag],[4,b+1,side,bit?pick:'q0']);
        return p>=0;
      });
      assert.equal(rows.length,128);
      v.pick=pick;
      for(const clock of ['wall_ns','event_ns']){
        const t=r.paired.clocks[clock];
        const check=(group,expected)=>{
          const sums=['q0',pick].map(tag=>group.filter(x=>x.tag===tag)
            .reduce((a,x)=>a+BigInt(x[clock]),0n));
          const work=ops*BigInt(group.length*2);
          const rates=sums.map(x=>Number(work)/Number(x*1000n));
          close(expected.baseline,rates[0]);close(expected.candidate,rates[1]);
          close(expected.percent,100*Number(sums[0]-sums[1])/Number(sums[1]));
          return rates;
        };
        v[clock]=check(rows,t.pooled);
        for(const side of [0,1])check(rows.filter(x=>x.side===side),t.sides[side]);
        for(let k=0;k<8;k++)check(rows.filter(x=>x.index===k+1),t.rotation[k]);
      }
    }
    out.push(v);
  }
  return {stages:out,qualification:null};
}
if(require.main===module){
  try{console.log(JSON.stringify(study(process.argv[2])))}
  catch{console.error('Missing or inconsistent original FP4 screen.');process.exitCode=1}
}
module.exports={study};
