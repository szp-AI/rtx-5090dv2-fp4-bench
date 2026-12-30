'use strict';
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path'),ok=require('node:assert/strict');
const m=require('./match102.cjs'),{hash,make,offsets,verify,reverse,anchored}=m;
const same=ok.deepStrictEqual;
const base=path.resolve(__dirname,fs.existsSync(path.resolve(__dirname,'../r57'))?'..':'../release');
const read=f=>fs.readFileSync(path.resolve(base,f));
const local=f=>JSON.parse(fs.readFileSync(path.join(__dirname,f)));
const G=3352000,U=32768,W=16384,MS=1000000;
const [H55,H57]=['2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6','d3094041419684018e02147de3d9a2a49eee0812015cde9c0e9046ce6eb4c63e'];
const pm=read('r55/fp4_bins.json.gz'),tab=read('r57/SHA256SUMS');
same(hash(pm),H55);same(hash(tab),H57);
const fp4=JSON.parse(z.gunzipSync(pm));
const names=Object.fromEntries(tab.toString().trim().split('\n').map(l=>l.split('  ').reverse()));
function load(kind,i){
 const file=kind+'.json.gz',v=read('r57/'+file);same(names[file],hash(v));
 const [bins,grid]=JSON.parse(z.gunzipSync(v)).count[i];
 if(kind==='fp4')same(bins.map(([t,e,a,x])=>[t,x]),fp4[i]);
 const parts=[],edges=[0],values=[];
 for(const [n,e,a,t] of bins){ok(n>=16000&&n<=16033&&a<=e&&e>0);edges.push(edges.at(-1)+n);values.push(t)}
 for(const row of grid){
    same(row.length,129);let t=row[0]*32;
    for(let h of row.slice(1)){
       const y=t+h*32;parts.push([t,y]);t=y;
    }
 }
 same(parts.length,21760);
 const j=bins.findIndex(([n,e,a,t])=>100*a>=99*e);
 ok(j>=0);
 let q=edges[j];
 for(let i=Math.max(0,j-2);i<j;i++)q-=bins[i][0]*bins[i][2]/bins[i][1];
 ok(Math.abs(q-Math.trunc(q)-0.5)>1e-8);
 return {parts,edges,values,onset:Math.round(q)};
}
function best(edges,values){
 const max=[0,0],hits=[];
 for(let r=0;r<values.length;r++){
    let sum=0;
    for(let l=r;l>=0;l--){
       sum+=values[l];
       const spans=edges[r+1]-edges[l],mandatory=l===r?0:edges[r]-edges[l+1];
       const gross=U*sum;
       if(gross>mandatory*G)max[0]=Math.max(max[0],Math.min(gross,G*spans));
       if(mandatory<MS&&spans>=MS){
          max[1]=Math.max(max[1],sum);
          if(gross>=G*MS){
             const core=l===r?0:sum-values[l]-values[r];
             hits.push([l,r,MS-mandatory,core,Math.ceil(MS*G/U)-core,sum]);
          }
       }
    }
 }
 return {max,hits:hits.sort((a,b)=>a[0]-b[0]||a[1]-b[1])};
}
function inspect(out,records){
 const {source,per_segment,goal_ops_ns,credit,rows,device_run,instantaneous_limit,sustained_verdict,pm_time_model}=out;
 same([source,per_segment,goal_ops_ns,credit,rows.length,device_run,instantaneous_limit,sustained_verdict,pm_time_model],
      [[H55,H57],W,G,U,12,false,null,null,true]);
 let n=0,links=0;
 for(let j=0;j<12;j++){
   const r=rows[j],kind=['fp4','int8','h16','h32'][Math.floor(j/3)];
   same([r.kind,r.index],[kind,j%3]);
   const {parts,edges,values,onset}=load(kind,j%3);
   const data=make(parts,edges,values,W);
   const result=offsets(data),[lo,hi]=result.open_ns;
   same([r.open_ns,r.lower_edges,r.upper_edges],[result.open_ns,result.lower_edges,result.upper_edges]);
   same([r.segments,r.bins,r.onset,r.margin],[parts.length,values.length,onset,Math.min(onset-lo,hi-onset)]);
   ok(r.margin>0);
   function proof(s,e,t,a,b,cert){
      ok(reverse(s,e,t,W,a,b));
      if(records)verify(s,e,t,W,a,b,records[n],cert);
      n++;links+=cert.links;
   }
   proof(parts,edges,values,lo,hi,r.allocation);
   if(kind!=='fp4')continue;
   const {max,hits}=best(edges,values);
   same(r.eligible,hits);
   const theoretical=[0,32,1024,4000,16000].map(p=>anchored(data,lo,hi,[500000,900000,950000,1000000,1500000,2000000],U,G,p));
   same(r.prefix,theoretical);
   for(let t=0;t<2;t++){
      const {left:l,right:h,begin:x,end:y,count,denominator:q,allocation}=t?r.at_ms:r.longest;
      same(q,2*G);
      const a=edges.map(v=>v*q);
      ok(l<h&&a[l]<x&&x<a[l+1]&&a[h]<y&&y<a[h+1]&&a.every(Number.isSafeInteger));
      same(count,data.sums[h+1]-data.sums[l]);
      if(t)same([count,y-x],[max[1],MS*q]);
      else same([count*U,y-x],[max[0],2*max[0]]);
      const grid=a.slice();grid.splice(h+1,0,y);grid.splice(l+1,0,x);
      const amounts=values.slice();amounts.splice(h+1,0,0);amounts.splice(l,0,0);
      proof(parts.map(([u,v])=>[q*u,q*v]),grid,amounts,q*lo,q*hi,allocation);
   }
   if(j!==1){same(hits,[]);continue}
   same(hits.length,1);
   const {job,bin,window,windows,cases}=r.neighbor;
   same([bin,window,windows,cases.length],[3,[60000,1060000],[[edges[3],56000],[60000,edges[4]]],2]);
   const cut=edges.concat(56000,...window).sort((a,b)=>a-b);
   const inside=[];let orig=0;
   for(let a=0;a<cut.length-1;a++){
      while(cut[a]>=edges[orig+1])orig++;
      inside.push(orig);
   }
   const start=n;
   for(const [i,c] of cases.entries()){
      const loss=max[1]-Math.ceil(G*MS/U)+i;
      const amounts=inside.map((p,k)=>cut[k]===edges[3]?loss:cut[k]===window[0]?values[3]-loss:
          cut[k]===56000||cut[k]===window[1]?0:values[p]);
      const totals=values.map(()=>0);
      amounts.forEach((v,i)=>{totals[inside[i]]+=v});same(totals,values);
      proof(parts,cut,amounts,lo,hi,c.allocation);
      const high=best(cut,amounts).max[1];
      const actual=amounts.reduce((s,v,k)=>s+((cut[k]>=window[0]&&cut[k+1]<=window[1])?v:0),0);
      same([c.count,c.ops,c.delta_ops,actual],[high,high*U,high*U-G*MS,high]);
      same(c.delta_ops>=0,!i);
   }
   if(records){
      const map=new Map();
      for(let j=0;j<2;j++)for(const [i,k,c] of records[start+j]){
         const key=i+','+k;
         map.set(key,(map.get(key)||0)+(j?c:-c));
      }
      same([...map].filter(v=>v[1]).sort(),[['3,'+job,1],['5,'+job,-1]]);
   }
 }
 same(n,20);if(records)same(records.length,n);
 return [n,links];
}
if(require.main===module){
 const args=process.argv.slice(2);ok(!args.length||args.length===1&&args[0]==='--pipe');
 const result=inspect(local('alignment102.json'),args.length?JSON.parse(fs.readFileSync(0,'utf8')):null);
 console.log('Backward allocations',result[0],args.length?'verified links '+result[1]:'no forward tables supplied');
}
module.exports={inspect,load,best};