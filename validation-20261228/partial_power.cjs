'use strict';
// Re-read the entire overlap and both incomplete tails, using integer UTC clocks.
const assert=require('node:assert/strict'),fs=require('node:fs'),power=require('./power_independent.cjs'),source=require('./prl_source.cjs');
const B=10n**9n, D=86400, work=2**53;
function review(file,first,next,report){
  const data=source.src(file), epoch=BigInt(data.binding.epoch);
  const log=source.checked(data,epoch);
  const [x,a]=power.load(first,1000000000,true),[y,b]=power.load(next,999713000,true);
  const base=log.plan.fixed,left=log.plan.additional;
  assert(data.parts.at(-1).reports.at(-1)[0]>=left+D);
  const start=(epoch+BigInt(left))*B;
  let seconds=0;
  for(let t=600;t<=D&&start+BigInt(t+4)*B<=b.at(-1);t+=600)seconds=t;
  assert(seconds&&seconds<D&&left+seconds<=base+D);
  const right=left+seconds;
  const count=times=>times.reduce((s,t)=>s+Number(t>left&&t<=right),0);
  const accepted=count(log.yes),confirmed=count(log.included);
  assert(confirmed>0);
  const scope=report.scope;
  power.verify(x,y,a,b,scope,start,seconds);
  const joule_per_confirmed_th=scope.utc_window.energy_mJ.map(v=>Number(BigInt(v)*1000000000n)/(work*confirmed));
  const expected={version:1,coverage:'interrupted',daily_board_kWh:null,daily_pass:null,
    primary_missing:[left-base,base+D-right],supplemental_missing:D-seconds,
    accepted,confirmed,seconds,scope,confirmed_th:confirmed*work/(seconds*1e12),joule_per_confirmed_th};
  for(let i=0;i<2;i++){
    assert(Math.abs(report.joule_per_confirmed_th[i]-joule_per_confirmed_th[i])<1e-12);
  }
  assert.deepEqual({...report,joule_per_confirmed_th},expected);
  return {samples:[x.length,y.length],accepted,confirmed,seconds,mean_W:scope.utc_window.mean_W,
      kWh:scope.utc_window.board_kWh,day_kWh:null};
}
if(require.main===module){
  const [file,one,two,report]=process.argv.slice(2);
  console.log(review(file,one,two,JSON.parse(fs.readFileSync(report,'utf8'))));
}
module.exports={review};
