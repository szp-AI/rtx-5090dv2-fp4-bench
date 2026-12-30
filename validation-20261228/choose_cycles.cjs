'use strict';
// Resolve every contest by direct counts of wins/losses; no sorting of programs.
const a=require('node:assert/strict'),fs=require('node:fs'),zip=require('node:zlib'),P=require('node:path');
const base=__dirname;
const old=require(P.join(base,'cycle_budget.cjs'));
const data=JSON.parse(fs.readFileSync(P.join(__dirname,'choose_cycles.json')));
const arms=['q0','c8x64','p16t0321u32','xv32O3'],modes=['I','M','P','S','W'];
const indices=[0,1,2,3],inputs=[3,4,5,6,7,8];
const methods={minA:[0,1],maxA:[0,-1],minE:[1,1],minEvent:[2,1],minP:[6,1]};
const sum=(v,f)=>v.reduce((n,x)=>n+f(x),0);
function raw(file){
  const {all,plain}=old.read(file);
  const p=JSON.parse(zip.gunzipSync(fs.readFileSync(file)));
  const matrix={};
  for(const key of modes){
    matrix[key]=inputs.map(i=>arms.map(tag=>{
      const select=r=>r.mode===key&&r.input===i&&r.implementation===tag;
      const z=all.filter(select);
      const src=plain.filter(r=>r.tag===tag&&r.index===i);
      a(z.length===4&&src.length===4);
      for(const g of [z,src]){
        a.deepEqual(g.map(x=>x.slot>>2).sort(),indices);
        a.deepEqual(g.map(x=>x.slot%4).sort(),indices);
      }
      a.deepEqual(src.map(r=>r.slot),z.map(r=>r.slot));
      const pc=key==='P'?sum(z,r=>{
         const g=p.groups[Math.floor(r.i/16)];
         const h=g.raw.find(x=>x.name===g.planned[r.slot]);
         a(Number.isSafeInteger(h.counters[4]));return h.counters[4]
      }):null;
      return [sum(z,r=>Number(r.a)),sum(z,r=>Number(r.e)),sum(z,r=>Number(r.event)),sum(z,r=>Number(r.wall)),
              sum(src,r=>r.event_ns),sum(src,r=>r.wall_ns),pc]
    }));
  }
  return matrix
}
function checks(doc){
  a.equal(doc.version,1);
  a.equal(doc.capture,'5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c');
  a.deepEqual(doc.inputs,inputs);a.deepEqual(doc.arms,arms);a.deepEqual(Object.keys(doc.matrix).sort(),modes);
  a.equal(doc.qualification,null);a.equal(doc.tensor_per_arm,8556380160);
  a.deepEqual(doc.fields,['A','E','event_ns','wall_ns','plain_event_ns','plain_wall_ns','P']);
  for(const key of modes){
    const u=doc.matrix[key];
    a.equal(u.length,6);
    for(const [i,part]of u.entries()){
      a.equal(part.length,4);
      for(const [j,x]of part.entries()){
        a.equal(x.length,7);a(x.slice(0,key==='P'?7:6).every(n=>Number.isSafeInteger(n)&&n>0));
        if(key!=='P')a.equal(x[6],null);
        a(x[0]<=x[1]&&x[2]<=x[3]&&x[4]<=x[5]);
        a.deepEqual(x.slice(4,6),doc.matrix.I[i][j].slice(4,6))
      }
      for(let t=0;t<(key==='P'?7:6);t++)a.equal(new Set(part.map(x=>x[t])).size,4)
    }
  }
}
function gather(n){
 return {places:Array.from({length:n},()=>Array(4).fill(0)),totals:Array.from({length:n},()=>[0,0])}
}
function finish(result,rows,j,start){
 for(let k=start;k<=5;k++){
    const winner=rows[j][k];
    const pos=rows.filter(x=>x[k]<winner).length;
    result.places[k-start][pos]++;
    result.totals[k-start][0]+=winner;result.totals[k-start][1]+=Math.min(...rows.map(x=>x[k]))
 }
}
function evaluate(matrix,kind){
 const [key,sign]=methods[kind];
 const r={groups:0,...gather(4),choice:[],reverse:Array(6).fill(0),thresholds:{},by_input:Array(6).fill(0),by_mode:{}};
 const h={choices:[],...gather(2)};
 const margins=[0,5,10,20];
 for(const d of margins)r.thresholds[d]=Array(5).fill(0);
 for(const mode of key===6?['P']:modes){
   const all=matrix[mode],training=indices.map(i=>sum(all,g=>g[i][key]));
   r.by_mode[mode]=0;
   for(const [input,g]of all.entries()){
      r.groups++;
      const vals=g.map(v=>v[key]*sign);
      const rest=g.map((v,i)=>(training[i]-v[key])*sign);
      a.equal(new Set(rest).size,4);
      const j=vals.indexOf(Math.min(...vals)),k=rest.indexOf(Math.min(...rest));
      r.choice.push(j);h.choices.push(k);
      finish(r,g,j,2);finish(h,g,k,4);
      for(const i of indices)for(const m of indices){
        if(vals[i]>=vals[m])continue;
        const x=g[i].slice(0,6).map(BigInt),y=g[m].slice(0,6).map(BigInt);
        const slower=(b,c,d)=>1000n*(b-c)>BigInt(d)*c;
        for(const d of margins){
          const z=r.thresholds[d];
          if(slower(x[2],y[2],d)){z[0]++;if(slower(x[3],y[3],d))z[2]++}
          if(slower(y[2],x[2],d))z[1]++;
          if(slower(x[4],y[4],d))z[3]++;
          if(slower(y[4],x[4],d))z[4]++;
        }
        if(x[2]<=y[2])continue;
        r.by_input[input]++;r.by_mode[mode]++;
        const stats=[x[1]<y[1],x[1]*y[2]-y[1]*x[2]<0n,x[0]*y[1]-y[0]*x[1]>=0n,...[3,4,5].map(t=>x[t]>y[t])];
        stats.forEach((flag,t)=>{if(flag)r.reverse[t]++})
      }
   }
 }
 return [r,h]
}
function verify(q,file){
 checks(q);if(file)a.deepEqual(raw(file),q.matrix);
 const s={plain:indices.map(j=>[4,5].map(k=>sum(q.matrix.I,block=>block[j][k]))),rank:{},holdout:{}};
 for(const name of Object.keys(methods))[s.rank[name],s.holdout[name]]=evaluate(q.matrix,name);
 a.deepEqual(s,q.study);
 return s
}
if(require.main===module){
 const z=verify(data,process.argv[2]);
 console.log('Replayed',z.rank.minA.groups,'contests, four positions per program.',process.argv[2]?'Source matched.':'Aggregates only.')
}
module.exports={verify,data,evaluate};
