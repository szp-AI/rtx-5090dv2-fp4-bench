'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path'),z=require('node:zlib');
function stats(rows){
  const margins_ns=[0,1000,100000,1000000],over=[0,0,0,0];
  let finish=0,event_ns=0,wall_ns=0,largest_event_minus_wall_ns=-Infinity;
  for(const r of rows){
    const {begin_ns:a,end_ns:b,wall_ns:w,event_ns:e,checked_ns:z,include_start:x}=r;
    assert([x,a,b,z,e,w].every(x=>Number.isSafeInteger(x)&&x>=0));
    assert(finish<=x&&x<=a&&a<b&&b<=z&&w===b-a&&e>0);
    finish=z;
    event_ns+=e;wall_ns+=w;
    largest_event_minus_wall_ns=Math.max(largest_event_minus_wall_ns,e-w);
    margins_ns.forEach((m,j)=>{if(e>w+m)over[j]++;});
  }
  const batches=rows.length;
  assert(batches>0&&wall_ns<=finish-rows[0].include_start);
  const sum_over=margins_ns.map(m=>event_ns-wall_ns>m*batches);
  return {batches,event_ns,wall_ns,largest_event_minus_wall_ns,margins_ns,over,sum_over};
}
function meter(s,t0,t1){
  assert(t0>=0&&t1>t0&&Number.isSafeInteger(t0)&&Number.isSafeInteger(t1));
  let x=-1,y=s.length;
  for(let i=s.length-1;i>=0;i--){
    const q=s[i];
    assert([q.start_ns,q.e0_ns,q.e1_ns,q.sample_ns].every(x=>Number.isSafeInteger(x)&&x>=0));
    assert(q.start_ns<=q.e0_ns&&q.e0_ns<=q.e1_ns&&q.e1_ns<=q.sample_ns);
    if(i+1<s.length)assert(q.sample_ns<s[i+1].start_ns);
    if(x<0&&q.e1_ns<=t0)x=i;
    if(q.e0_ns>=t1)y=i;
  }
  assert(x>=0&&x<y&&y<s.length);
  let max_entry_gap_ns=0,max_lower_ns=0,max_upper_ns=0,worst_edge=-1,possibly_over_one_s=0,certainly_over_one_s=0;
  for(let i=y;i>x;i--){
    const a=s[i-1],b=s[i],min=b.e0_ns-a.e1_ns,max=b.e1_ns-a.e0_ns;
    max_entry_gap_ns=Math.max(max_entry_gap_ns,b.start_ns-a.start_ns);
    max_lower_ns=Math.max(max_lower_ns,min);
    if(max>=max_upper_ns){max_upper_ns=max;worst_edge=i-1;}
    if(min>1e9)certainly_over_one_s++;
    if(max>1e9)possibly_over_one_s++;
  }
  return {bracket:[x,y],max_entry_gap_ns,max_lower_ns,max_upper_ns,worst_edge,
     possibly_over_one_s,certainly_over_one_s,one_second:certainly_over_one_s?'exceeded':possibly_over_one_s?'uncertain':'covered'};
}
function phase(d,k){
  const rows=d.rows.slice(k);
  return {whole:stats(d.rows),active:stats(rows),energy:meter(d.samples,rows[0].include_start,rows.at(-1).checked_ns),qualification:null};
}
module.exports={stats,meter,phase};
if(require.main===module&&process.argv[2]==='--test'){
  const lines=fs.readFileSync(0,'utf8').trim().split(/\r?\n/);
  for(const line of lines){const [d,k,w]=JSON.parse(line);assert.deepEqual(phase(d,k),w);}
  console.log('GPU time controls',lines.length);
}else if(require.main===module){
  const dir=path.resolve(process.argv[2]??__dirname);
  const raw=n=>JSON.parse(z.gunzipSync(fs.readFileSync(path.join(dir,n+'.json.gz'))));
  const v={screen:phase(raw('measured'),20),balance:phase(raw('paired'),2)};
  if(!process.argv[2])assert.deepEqual(v,JSON.parse(fs.readFileSync(path.join(dir,'timing.json'))));
  console.log(JSON.stringify(v));
}
