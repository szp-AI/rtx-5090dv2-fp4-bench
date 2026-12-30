'use strict';
// Node 24. Compute only differences, without emitting absolute clock fields.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const assert=require('node:assert/strict');
const file=name=>fs.readFileSync(path.join(process.argv[2],name));
const obj=name=>JSON.parse(file(name),(key,v,context)=>
  key==='utc_origin_ns'?BigInt(context.source):v);
const N=1000000000n;
function integrate(rows){
  let e=0n,d=0n;
  for(let i=1;i<rows.length;i++){
    const a=rows[i-1],b=rows[i];
    assert(b[0]===a[0]+1n&&b[1]>a[3]&&b[4]>=a[4]);
    e+=b[4]-a[4];
    d+=(b[1]-a[1])+(b[2]-a[2]);
  }
  assert(d>0n&&d<2n**53n&&e<2n**53n);
  return [Number(e),Number(d)];
}
function main(){
  const start=obj('monitor_method.json').utc_origin_ns;
  const sec=JSON.parse(z.gunzipSync(file('coenergy.json.gz')));
  assert(Number.isSafeInteger(sec.origin_delta_ns));
  const second=start+BigInt(sec.origin_delta_ns);
  const series=obj('series.json');
  const data=z.gunzipSync(file('monitor.csv.gz')).toString('ascii').trim().split(/\r?\n/);
  const rows=data.slice(1,72002).map(line=>line.split(',').map(BigInt));
  const local=rows.slice(59400,63001);
  const gaps=[];
  for(let i=1;i<series.length;i++){
    const a=BigInt(series[i-1].z)*N,b=BigInt(series[i].a)*N;
    if(start+local[0][15]<a&&a<start+local[1800][15]&&
       start+local[1800][15]<b&&b<start+local.at(-1)[15])gaps.push([a,b]);
  }
  assert.equal(gaps.length,1);
  const [a,b]=gaps[0];
  assert.equal(b-a,897n*N);
  const other=sec.rows.map(row=>row.map(v=>{assert(Number.isSafeInteger(v));return BigInt(v);}));
  function segment(x,t,m){
    const hits=x.filter(r=>t+r.at(-1)>a+m*N&&t+r.at(-1)<=b-m*N);
    return [hits.length,...integrate(hits)];
  }
  const intervals=[0n,1n,5n,60n].map(m=>[segment(local,start,m),segment(other,second,m)]);
  const low=local.filter(r=>r[11]<90n&&start+r[15]>a&&start+r[15]<=b).length;
  console.log(JSON.stringify([[integrate(rows),integrate(local)],intervals,low]));
}
try{main();}catch{process.exitCode=1;}
