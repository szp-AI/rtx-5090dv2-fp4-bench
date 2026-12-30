'use strict';
// Independent allocation and capacity checker. Each job is a fixed amount of work.
const ok=require('node:assert/strict'),crypto=require('node:crypto');
const same=ok.deepStrictEqual,nat=x=>Number.isSafeInteger(x)&&x>=0,hash=x=>crypto.createHash('sha256').update(x).digest('hex');
function before(x,y){return x-y}
function make(parts,edges,values,unit){
 ok(nat(unit)&&unit>0&&parts.length>0);
 same(edges.length,values.length+1);ok(values.every(nat));
 ok(edges.every((v,j)=>Number.isSafeInteger(v)&&(!j||v>edges[j-1])));
 const starts=[],ends=[],sums=[0];
 for(const [a,b] of parts){ok(Number.isSafeInteger(a)&&Number.isSafeInteger(b)&&a<b);starts.push(a);ends.push(b)}
 starts.sort(before);ends.sort(before);
 for(const v of values)sums.push(sums.at(-1)+v);
 same(sums.at(-1),starts.length*unit);ok(nat(sums.at(-1)));
 return {starts,ends,sums,values,unit,edges};
}
function offsets(rows){
 const {edges,sums,starts,ends,unit}=rows;
 // Scan every bin edge in time order. The indices advance by complete jobs.
 let a=0,b=0,lo=-Infinity,hi=Infinity,lower_edges=[],upper_edges=[];
 for(let j=0;j<edges.length;j++){
   const t=edges[j],n=sums[j];
   while((a+1)*unit<=n)a++;
   while(b*unit<n)b++;
   if(a<ends.length){
      const x=t-ends[a];
      if(x>lo){lo=x;lower_edges=[]}
      if(x===lo)lower_edges.push(j);
   }
   if(b>0){
      const x=t-starts[b-1];
      if(x<hi){hi=x;upper_edges=[]}
      if(x===hi)upper_edges.push(j);
   }
 }
 return {open_ns:[lo,hi],lower_edges,upper_edges};
}
function verify(parts,edges,values,unit,lo,hi,rows,cert){
 ok(lo<hi&&rows.length===cert.links&&rows.length<=parts.length+values.length+2);
 const left=Array(parts.length).fill(unit),right=values.slice(),pairs=new Set();
 const raw=Buffer.alloc(rows.length*12);
 for(const [k,v] of rows.entries()){
    ok(v.length===3&&v.every(nat));
    const [i,j,n]=v;
    ok(n>0&&left[j]>=n&&right[i]>=n);
    const id=i*parts.length+j;
    ok(nat(id)&&!pairs.has(id));pairs.add(id);
    const [s,e]=parts[j];
    // For any strictly interior shift there is positive overlap.
    ok(edges[i+1]-s>=hi&&edges[i]-e<=lo);
    left[j]-=n;right[i]-=n;
    for(let r=0;r<3;r++)raw.writeUInt32LE(v[r],12*k+4*r);
 }
 ok(left.every(t=>t===0)&&right.every(t=>t===0));
 same(cert,{links:rows.length,mass:unit*parts.length,digest:hash(raw)});
}
// Fill from the rightmost bin. Allocate to the remaining job with the latest
// release. This is deliberately opposite to the forward Python implementation.
function reverse(parts,edges,values,unit,lo,hi){
 const order=parts.map(([s,e])=>[s+hi,e+lo,unit]).sort((a,b)=>a[1]-b[1]);
 const heap=[];
 function add(x){
   let i=heap.length;
   while(i){
      let j=(i-1)>>1;
      if(heap[j][0]>=x[0])break;
      heap[i]=heap[j];i=j;
   }
   heap[i]=x;
 }
 function remove(){
    const x=heap.pop();if(!heap.length)return;
    let i=0;
    while(i*2+1<heap.length){
       let j=i*2+1;
       if(j+1<heap.length&&heap[j+1][0]>heap[j][0])j++;
       if(heap[j][0]<=x[0])break;
       heap[i]=heap[j];i=j;
    }
    heap[i]=x;
 }
 for(let j=values.length-1;j>=0;j--){
   while(order.length&&order.at(-1)[1]>=edges[j])add(order.pop());
   let mass=values[j];
   while(mass){
      const x=heap[0];
      if(!x||x[0]>edges[j+1])return false;
      let d=Math.min(mass,x[2]);mass-=d;x[2]-=d;
      if(!x[2])remove();
   }
 }
 return order.length+heap.length===0;
}
function anchored(rows,lo,hi,goals,credit,rate,pad){
 const {starts,ends,sums,values,unit,edges}=rows;
 ok(starts[0]===0&&edges[0]===0&&lo<hi&&nat(pad));
 // Invert both cumulative step functions by counting the first n units.
 // Plateaus need only the bin totals and integer multiples of the job size.
 const levels=Array.from(new Set([...sums,...ends.map((_,k)=>(k+1)*unit)])).sort(before);
 const windows=goals.map(t=>[t,0,0]),best=[0,0];
 let bin=1,job=0;
 for(let mass of levels){
    if(!mass)continue;
    while(sums[bin]<mass)bin++;
    while((job+1)*unit<mass)job++;
    const guaranteed=Math.min(ends[job],edges[bin]-lo)+2*pad;
    const allowed=Math.max(starts[job],edges[bin-1]-hi)-2*pad;
    if(guaranteed*rate<=credit*mass)best[0]=mass;
    if(allowed*rate<credit*mass)best[1]=mass;
    for(const win of windows){
       if(guaranteed<=win[0])win[1]=mass;
       if(allowed<win[0])win[2]=mass;
    }
 }
 return {pad_ns:pad,windows,units_at_threshold:best};
}
module.exports={hash,make,offsets,verify,reverse,anchored};