'use strict';
// Independent verifier. Solve inequalities t_v - t_u <= weight as a
// feasibility graph. Find the least integer slack by bisection.
const assert=require('node:assert/strict');
function evaluate(t,us,n){
  const u=us.map(q=>q*1000);
  assert(t.length===4&&u.length===4&&n.length===4&&n[0]===0&&u[0]===0);
  let active=t[0][0],ref=0,h=0,r=0;
  for(let i=0;i<4;i++){
    assert(t[i][0]<=t[i][1]&&(!i||t[i-1][1]<=t[i][0]));
    if(i){
      assert(n[i]>=n[i-1]&&u[i]>=u[i-1]);
      active=Math.max(active+n[i]-n[i-1],t[i][0]);
      ref=Math.max(ref+n[i]-n[i-1],u[i])
    }
    h=Math.max(h,active-t[i][1]);r=Math.max(r,ref-u[i])
  }
  function feasible(slack){
    const edges=[]; // nodes 0..3 are sample times, 4 host zero, 5 offset
    for(let i=0;i<4;i++){
      edges.push([4,i,t[i][1]],[i,4,-t[i][0]],[5,i,u[i]+slack],[i,5,-u[i]]);
      if(i)edges.push([i,i-1,n[i-1]-n[i]])
    }
    const distance=new Array(6).fill(0);
    for(let j=0;j<6;j++){
      let changed=false;
      for(const [x,y,w] of edges)if(distance[y]>distance[x]+w){
        distance[y]=distance[x]+w;changed=true;
      }
      if(!changed)return true
    }
    return false
  }
  let s=null;
  if(!h){
    let a=-1,b=t[3][1]-t[0][0]+u[3]+1;
    assert(feasible(b));
    while(b-a>1){
      let m=Math.floor((a+b)/2);
      if(feasible(m))b=m;else a=m
    }
    s=b
  }
  return {host_excess_ns:h,reference_excess_ns:r,least_slack_ns:s,compatible:!h&&s<=1e6};
}
function tighten(raw,report){
  const z=raw.clock_events;
  report.alignment={};
  for(const [name,field] of Object.entries(report.fields)){
    if(field.state!=='reported'){report.alignment[name]=null;continue}
    const x=z.values[name],corr=evaluate(z.times,x.us,x.ns);
    report.alignment[name]=corr;
    if(!corr.compatible)report.fields[name]={state:'inconsistent'};
  }
  return report
}
if(require.main===module){
  const seq=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
  for(const [t,u,n,r] of seq)assert.deepEqual(evaluate(t,u,n),r);
  console.log('Joint timestamp cases',seq.length);
}
module.exports={tighten,evaluate};

