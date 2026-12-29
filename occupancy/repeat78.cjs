'use strict';
// Independent fixed-slot reconstruction. Only used by the offline Python reader.
const fs=require('node:fs'), ok=require('node:assert/strict');
const buf=fs.readFileSync(process.argv[2]);
ok.equal(require('node:crypto').createHash('sha256').update(buf).digest('hex'),
         '0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31');
const d=JSON.parse(require('node:zlib').gunzipSync(buf));
const [plan,times]=JSON.parse(fs.readFileSync(0));
const pairs={},outside={};
const values=r=>[r.end_ns-r.begin_ns,r.end_ns-r.submit_ns,r.event_ns];
function record(key,left,right){
  const [n,s]=pairs[key]??=[[0,0,0,0],[0,0,0]];
  const i=Number(left.event_ns>33e6)*2+Number(right.event_ns>33e6);
  n[i]++;
  values(left).forEach((u,j)=>{s[j]+=values(right)[j]-u;});
}
for(let part=143;part>=0;part--){
  const start=12+16*part;
  const r=d.rows.slice(start,start+16);
  const off=d.groups[Math.floor(part/3)]===null;
  const collect=!off && part%3===1;
  r.forEach((v,k)=>{
    ok.equal(v.phase,collect?'profiled':'plain');
    if(k>=2)ok.equal(v.tag===r[k-2].tag,k%4===1);
    if(!collect && (k%2===0||k===1||k===15)){
      const totals=outside[v.tag]??=[0,0,0,0];
      [1,...values(v)].forEach((x,j)=>{totals[j]+=x;});
    }
  });
  if(collect)continue;
  for(const k of [3,7,11]){
    const a=r[k], b=r[k+2];
    record(a.tag,a,b);
    if(a.tag!=='half')continue;
    const labels=[off?'off':'flanks','slot'+b.slot,'input'+a.index,
                  'turn'+Math.floor(part/36),'middle_'+r[k+1].tag];
    const before=13+2*(start+k);
    if(d.checkpoints.slice(before-1,before+5).every(x=>x[1]===-1))labels.push('no_poll');
    labels.forEach(s=>record(s,a,b));
  }
}
ok.equal(plan.length,1286);
const at=i=>plan[i][6];
const select=i=>plan[i][0]==='score' && plan[i][3]===0 && at(i)===29 && at(i-1)===14;
const matches=[],direction={};
for(let i=10;i<plan.length;i++){
  if(!select(i)||at(i-2)!==14)continue;
  for(let j=10+(i-10)%20;j<plan.length;j+=20){
    if(!select(j)||at(j-2)!==29)continue;
    if(plan[i][1]!==plan[j][1] || plan[i][2]!==plan[j][2])continue;
    if(at(i-3)!==at(j-3)||at(i-4)!==at(j-4))continue;
    matches.push([i,j]);
    const slot=direction[plan[j][2]]??=[0,0,0];
    slot[0]++;slot[1]+=Number(j>i);slot[2]+=j-i;
    if(times){
      slot[3]??=[0,0,0];
      for(let k=0;k<3;k++)slot[3][k]+=times[j][k]-times[i][k];
    }
  }
}
console.log(JSON.stringify([{pairs,outside},matches,direction]));
