'use strict';
// Maximal simple path from each lower bound to each endpoint on a six-node cycle.
const a=require('node:assert/strict'),c=require('node:crypto'),z=require('node:zlib'),fs=require('node:fs'),path=require('node:path');
const {readRun}=require('./check74.cjs');
function earliest(t,r,g,h){
  const u=[0],l=[0],lo=i=>Math.max(0,t[i]*(1000-g)-h),hi=i=>t[i]*(1000+g)+h;
  for(let i=0;i<5;i++){u.push(u[i]+hi(i));l.push(l[i]+lo(i))}
  if(l[5]>hi(5)||u[5]<lo(5))return null;
  const lower=Array(6).fill(0);
  for(let j=0;j<6;j+=2)for(let i=0;i<6;i++){
    const f=i>=j?l[i]-l[j]:l[5]-l[j]-hi(5)+l[i];
    const b=i<=j?u[i]-u[j]:lo(5)-u[j]-u[5]+u[i];
    lower[i]=Math.max(lower[i],r[j/2]+Math.max(f,b));
  }
  return lower;
}
function run(rows,p,pad){
  const ctx=c.createHash('sha256'),record=Buffer.alloc(48);
  let tight=Infinity,position=null,prior=Array(6).fill(0);
  for(let [i,row] of rows.entries()){
    const prev=prior;
    const launch=i+1<rows.length?rows[i+1][2]:row[3];
    const anchor=[Math.max(prev[1],1000*row[1]),prev[3],Math.max(prev[5],1000*launch)];
    const v=earliest(row.slice(8),anchor,p,pad);
    if(v===null)return {feasible:false,cycle:i};
    for(let j=0;j<6;j++){
       a(Number.isSafeInteger(v[j])&&v[j]>=0);
       if(j%2===0)a(v[j]>=anchor[j/2]);
       const q=row[8+j],dt=j===5?v[5]-v[0]:v[j+1]-v[j];
       a(dt>=0&&Math.abs(dt-1000*q)<=p*q+pad);
       record.writeBigInt64LE(BigInt(v[j]),8*j);
    }
    ctx.update(record);prior=v;
    const room=row[5]*1000-v[5];
    if(room<0)return {feasible:false,deadline:i,miss_ps:-room};
    if(room<tight){tight=room;position=i}
  }
  return {feasible:true,witness:ctx.digest('hex'),tightest_ps:tight,position};
}
function measure(doc,b){
  const {rows,start_ns,end_ns,units}=doc.segment,t=1000*(end_ns-start_ns);
  a.equal(rows.length,units);a(Number.isSafeInteger(t));
  const trial=[0,1,5,10].map(p=>{
    const pad=2000000,r=run(rows,p,pad);
    if(r.feasible){
       let early=t,late=t;
       for(let v of rows){
          early-=(1000+p)*v[10]+pad;late-=Math.max(0,(1000-p)*v[10]-pad);
       }
       r.outside_ps=[Math.max(0,early),late];
    }
    return {permille:p,pad_ps:pad,...r};
  });
  return {source:c.createHash('sha256').update(b).digest('hex'),shots:units,span_ps:t,trial};
}
function test(){
  const v=[0,0,0,0,0,12,0,0,1,0,10,0,1,12],q=[1,1,1,1,0,13,0,0,1,0,10,0,1,12];
  a(run([v],0,0).feasible&&run([q],0,0).feasible);
  a.deepEqual(run([v,q],0,0),{feasible:false,deadline:1,miss_ps:9000});
  q[5]=22;a(run([v,q],0,0).feasible);
  q[2]=12;a.equal(run([v,q],0,0).deadline,0);
  q[2]=1;q[13]=9;a.equal(run([v,q],0,0).cycle,1);
  a.deepEqual(earliest([1,2,3,4,5,15],[0,30,15600],0,100),[5400,6300,8400,11500,15600,20500]);
}
if(require.main===module){
  const load=n=>JSON.parse(fs.readFileSync(path.join(__dirname,n)));
  test();
  if(process.argv[2]==='--test')console.log('Path checks passed');
  else if(process.argv.length===3){
    const b=fs.readFileSync(process.argv[2]);console.log(JSON.stringify(measure(JSON.parse(z.gunzipSync(b)),b)));
  } else {
    const cat=load('catalog74.json'),m=load('streams74.json');
    for(let k of ['pilot','duration']){
      const b=readRun(cat[k],k),data=measure(JSON.parse(z.gunzipSync(b)),b);
      a.deepEqual(data,m[k]);
      console.log('Cross-launch replay',k,data.shots,data.trial.map(v=>v.feasible));
    }
  }
}
module.exports={earliest,measure,run};
