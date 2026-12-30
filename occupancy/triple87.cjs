'use strict';
// Rebuild every label and prefix, then use an independent least-squares fit.
const check=require('node:assert/strict');
const [tests,gaps]=JSON.parse(require('node:fs').readFileSync(0));
const names=['q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e'];
const seq=n=>Array.from({length:n},(_,i)=>i);
function build(sign,swap){
  const trail=[0,1,2,3], groups=[];
  for(const [i,word] of ['012','021','102','120','201','210'].entries()){
    for(const [rank,c] of [...word].entries()){
      const h=+c, s=sign*[1,3,5,7][(i+h)%4];
      const id=k=>(i+3*h+s*k+128)%8;
      const rows=[];
      for(let r=0;r<8;r++){
        const columns=swap?[0,7,3,4,5,2,1,6]:[0,2,3,4,5,7,1,6];
        for(const offset of columns){
          const arm=id(offset+r);
          const key=trail.slice(-3).reduce((x,v)=>8*x+v,i);
          rows.push({i,h,r,rank,arm,key,fourth:trail.at(-4),extra:id(r+6)});
          trail.push(arm);
        }
      }
      groups.push(rows);
    }
  }
  return groups;
}
const A=build(1,false), B=build(1,true), rev=build(-1,false);
const focus=q=>q.filter(rows=>rows[0].h===2).flat();
const f=focus(A), r=focus(rev);
let both;
for(const [trial,rows] of tests.entries()){
  const series=trial%2?r:f, keys=new Map();
  for(const v of (trial<2?f:[...f,...r]).slice().reverse()){
    keys.set(v.key,500000-750000*((v.arm===7)+(v.extra===7)));
  }
  check.equal(keys.size,trial<2?330:654);
  both=keys;
  check.equal(rows.length,384);
  series.forEach((v,j)=>{
    const x=rows[j], ns=30500000+(keys.get(v.key)??0);
    check.deepEqual([x.index,x.row,x.column,x.rank,x.tag],[v.i+3,v.r,j%8,v.rank,names[v.arm]]);
    check.deepEqual([x.wall_ns,x.inside_ns,x.event_ns],[ns,ns-10000,ns-20000]);
  });
  for(const clock of ['wall_ns','inside_ns','event_ns'])for(const b of [0,1]){
    const total=(t,k,j)=>rows.reduce((a,x)=>a+((x.tag===names[t]&&(!k||x[k]!==j))?x[clock]:0),0);
    const x=total(7), y=total(b);
    let ok=y*100000>=x*102244 && 70093866270720n*48n*10n>=23117824n*BigInt(x);
    ok=ok&&seq(6).filter(i=>x-total(7,'index',3+i)<y-total(b,'index',3+i)).length>=5;
    for(const k of ['index','row','column','rank'])for(const j of new Set(rows.map(v=>v[k])))
      if(total(7,k,j)>=total(b,k,j))ok=false;
    check.equal(ok,trial!==1);
  }
}
function solve(M){
  for(let i=0;i<7;i++){
    const d=M[i][i];check(d>1e-8);
    M[i]=M[i].map(x=>x/d);
    for(let j=0;j<7;j++)if(j!==i){
      const v=M[j][i];
      M[j]=M[j].map((x,k)=>x-v*M[i][k]);
    }
  }
  return [0,...M.map(q=>q[7])];
}
let slots=0, fits=0, comparisons=0;
for(let g=0;g<18;g++){
  const a=A[g],b=B[g];
  for(let j=0;j<64;j++)if(a[j].arm!==b[j].arm){
    check.equal(a[j].key,b[j].key);slots++;
  }
  for(const d of [Array(8).fill(0),[0,0,17000,-12000,11000,8000,9000,-900000],null]){
    if(!d && a[0].h!==1)continue;
    const y=(v,j,phase)=>!d ? ([4,7].includes(v.fourth)?650000:-650000) : 30500000+557*v.r*(j%8)+3487*v.i+31*v.rank+
      phase*(228000+14000*v.r)+(both.get(v.key)??0)+d[v.arm];
    const m=seq(7).map(()=>Array(8).fill(0));
    for(let r=0;r<8;r++){
      const j=8*r+1,k=j+4;
      const delta=(y(a[j],j,0)-y(b[j],j,1)+y(b[k],k,1)-y(a[k],k,0))/2;
      const row=seq(7).map(t=>+(a[j].arm===t+1)-+(b[j].arm===t+1));
      const rhs=[...row,delta];
      for(let u=0;u<7;u++)for(let v=0;v<8;v++)m[u][v]+=row[u]*rhs[v];
    }
    const est=solve(m);
    if(!d){
      for(let t=0;t<2;t++)check(Math.abs(est[t]-est[4]-gaps[a[0].i][t])<1e-6);
      continue;
    }
    for(let i=0;i<8;i++)for(let j=0;j<i;j++){
      check(Math.abs(est[i]-est[j]-d[i]+d[j])<1e-6);comparisons++;
    }
    fits++;
  }
}
console.log(JSON.stringify([tests.length,slots,fits,comparisons]));
