'use strict';
// Numeric checks for the entire plain/draw vector sequence, independently
// from the panel totals. Source and score verification remain in review132.py.
const fs=require('node:fs'),a=require('node:assert/strict');
const active=new Map([[106,[30,768,864,192]],['trial',[24,384,1728,96]],[113,[24,384,576,96]]]);
const integer=(v,lo,hi)=>a(Number.isSafeInteger(v)&&v>=lo&&v<=hi);
function check(src){
 const [lead,n,d,tail]=active.get(src.stage);
 const {rows,vectors,gap_ns,event_excess,polls,usable,observed_end_ns:end}=src;
 a.equal(rows,lead+n+d+tail);
 a.equal(vectors.length,n+d);
 integer(end,11900000001,119999999999);
 integer(polls,18,4*rows+29);
 integer(gap_ns,1,end-11900000001);
 integer(event_excess,0,rows);
 a.equal(typeof usable,'boolean');
 if(usable){a.equal(event_excess,0);a(gap_ns<=1e9)}
 const latest=BigInt(end),idle=11900000000n,gap=BigInt(gap_ns);
 // q polls imply at least ceil((q + 1) / 2) readings including forced ones.
 const minSamples=BigInt(Math.floor(polls/2)+1);
 a(idle+(minSamples-15n)*205000000n<latest);
 let faults=0,seen=0,first=0n,prior=0n;
 const assignment=[];
 if(src.stage==='trial'){
   for(let i=0;i<6;i++)assignment.push(...Array(64).fill(0),...Array(288).fill(1));
 }else{
   assignment.push(...Array(n).fill(0),2,...Array(d-1).fill(1));
 }
 for(const v of vectors){
   a.equal(v.length,6);v.forEach(x=>integer(x,0,120000000000));
   const [start,prep,elapsed,inner,event,finish]=v.map(x=>BigInt(x));
   a(elapsed<1400000000n&&event<1200000000n&&prep>0n&&finish>0n);
   a(inner>0n&&elapsed>=inner&&event>0n);
   if(seen===0){
     first=start;a(first>idle+1n+BigInt(lead)*4n);
   }else{
     const free=start-prior-1n;
     a(free>=BigInt(assignment[seen])&&free<gap);
   }
   a(elapsed<=gap);
   if(event>(1000n*elapsed+2000000n)/999n)faults++;
   prior=start+prep+elapsed+finish;
   seen++;
 }
 a.equal(seen,assignment.length);
 a(prior+4n*BigInt(tail)+2n<latest);
 a(prior+4n*BigInt(tail)-3n<111000000000n);
 a(BigInt(polls-14)*gap>=prior-first+4n*BigInt(tail+lead)+2n);
 integer(event_excess-faults,0,tail+lead);
 return [seen,faults]
}
function exercise(doc){
 a.equal(doc.kind,'clock fixtures');
 a.deepEqual(doc.cases.map(x=>x.source.stage),Array.from(active.keys()));
 let pairs=0,edges=0,tested=0;
 for(const {source:s,groups} of doc.cases){
   const [lead,n,d,tail]=active.get(s.stage),v=s.vectors;
   a.deepEqual(check(s),[n+d,0]);tested+=n+d;
   const used=new Set();
   for(const [i,j] of groups){
      a(i<j&&i>=0&&j<v.length);a(!used.has(i)&&!used.has(j));used.add(i);used.add(j);
      const delta=i=>s.stage==='trial'?i%352:i;
      a(delta(i)%8===0&&delta(j)%8===1 || delta(j)%8===0&&delta(i)%8===1);
      const before=v[i][4]+v[j][4];
      v[i][4]+=100000;v[j][4]-=100000;
      a.equal(v[i][4]+v[j][4],before);a.throws(()=>check(s));
      a.deepEqual(check({...s,usable:false,event_excess:1}),[n+d,1]);
      v[i][4]-=100000;v[j][4]+=100000;pairs++;
   }
   for(let i=0;i<v.length;i++){
      const row=v[i];
      // Test both adjacent integer thresholds on every exported row.
      const k=Math.floor((1000*row[2]+2000000)/999);
      a(k>=row[4]&&k+1<1200000000);
      a(999*k<=1000*row[2]+2000000&&999*(k+1)>1000*row[2]+2000000);
      row[4]=k;
   }
   a.deepEqual(check(s),[n+d,0]);
   for(const row of v)row[4]++;
   a.throws(()=>check(s));a.throws(()=>check({...s,usable:false,event_excess:n+d-1}));
   a.deepEqual(check({...s,usable:false,event_excess:n+d}),[n+d,n+d]);
   a.deepEqual(check({...s,usable:false,event_excess:n+d+lead+tail}),[n+d,n+d]);
   for(const row of v)row[4]--;
   for(const [field,x] of [['observed_end_ns',120000000000],['polls',1],['polls',999999],
     ['gap_ns',1],['event_excess',lead+tail+1]]){
       a.throws(()=>check({...s,[field]:x,usable:false}));edges++;
   }
   const j=s.stage==='trial'?64:n;
   const end=v[j-1][0]+v[j-1][1]+v[j-1][2]+v[j-1][5];
   v[j][0]=end+(s.stage==='trial'?1:2);a.throws(()=>check(s));edges++;
 }
 a.deepEqual([tested,pairs,edges],[4704,192,18]);
 console.log('CPU fixtures',tested,'vectors at adjacent boundaries,',pairs,'pairs,',edges,'additional failures');
}
if(require.main===module){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--pipe')exercise(JSON.parse(fs.readFileSync(0,'utf8')));
 else{
   a.equal(args.length,2);a.equal(args[0],'--read');
   const doc=JSON.parse(fs.readFileSync(args[1],'utf8'));
   a.equal(doc.schema,132);a.equal(doc.kind,'short screens');
   const list=doc.records.filter(x=>active.has(x.stage));
   a(list.length>0);a.deepEqual(list.map(x=>x.stage),Array.from(active.keys()).slice(0,list.length));
   const totals=list.map(x=>check(x));
   console.log('Timing constraints only, exported counts and visible excesses',totals);
 }
}
module.exports={check};
