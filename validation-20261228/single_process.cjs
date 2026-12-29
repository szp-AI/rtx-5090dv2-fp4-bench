// Independently roll one second at a time. No raw sample is exported.
'use strict';
const fs=require('node:fs'),P=require('node:path'),Z=require('node:zlib'),H=require('node:crypto');
const a=require('node:assert/strict'),D=86400;
const read=k=>fs.readFileSync(P.join(__dirname,k+'.json'));
const parse=k=>JSON.parse(read(k));
const modes=['reported','no_error'];
function start(){return {runs:0,eligible:0,longest_s:0,confirmed:new Map(),all_replies:new Map(),area:null}}
function add(tab,key){tab.set(key,1+(tab.get(key)||0))}
function pack(m){
  if(!m.size)return null;
  const first=Math.min(...m.keys()),last=Math.max(...m.keys());
  return [first,Array.from({length:last-first+1},(_,i)=>m.get(i+first)||0)];
}
function scan(parts,width=D){
  const result={};
  for(const {reports:rs,outcomes,version:v} of parts){
    if(!rs.length)continue;
    a(/^\d+[.]\d+[.]\d+$/.test(v));
    const doc=result[v]??={reported:start(),no_error:start()};
    const L=rs[0][0],R=rs.at(-1)[0],size=R-L+1;
    a(size>0&&size<10000000);
    const speeds=new Int32Array(size).fill(-1),errors=new Uint8Array(size);
    const credits=new Int32Array(size),replies=new Int32Array(size);
    for(let i=1;i<rs.length;i++){
      const [when,speed]=rs[i];
      if(speed!==null)speeds.fill(speed,rs[i-1][0]-L+1,when-L+1);
    }
    let seen=0;
    for(const [t,kind] of outcomes){
      if(kind==='ok')seen++;
      if(t<=L||t>R)continue;
      const pos=t-L;
      if(kind==='ok'&&seen<=rs.at(-1)[2])credits[pos]++;
      if(['ok','stale','invalid'].includes(kind))replies[pos]++;
      if(kind==='closed'||kind==='error')errors[pos]=1;
    }
    for(const mode of modes){
      const cell=doc[mode];
      cell.runs++;
      let len=0,area=0,x=0,y=0,eligible=false;
      for(let t=1;t<size;t++){
        if(speeds[t]<0||(mode==='no_error'&&errors[t])){
          len=0;area=0;x=0;y=0;continue;
        }
        len++;area+=speeds[t];x+=credits[t];y+=replies[t];
        if(len>cell.longest_s)cell.longest_s=len;
        if(len<width)continue;
        eligible=true;
        if(len>width){area-=speeds[t-width];x-=credits[t-width];y-=replies[t-width]}
        add(cell.confirmed,x);add(cell.all_replies,y);
        if(!cell.area)cell.area=[area,area];
        if(area<cell.area[0])cell.area[0]=area;
        if(area>cell.area[1])cell.area[1]=area;
      }
      if(eligible)cell.eligible++;
    }
  }
  for(const version of Object.values(result))for(const cell of Object.values(version)){
    for(const k of ['confirmed','all_replies'])cell[k]=pack(cell[k]);
  }
  return result;
}
function validate(doc){
  const prior=parse('session_extension');
  a.equal(doc.schema,'single-process-days-1');a.equal(doc.power,null);a.equal(doc.settlement,null);
  a.equal(H.createHash('sha256').update(read('session_extension')).digest('hex'),doc.prior);
  const union=require('./session_extension.cjs').validate(prior);
  a.deepEqual(Object.keys(doc.versions).sort(),['2.22.7','2.23.0']);
  function counts(row){
    const [lo,v]=row;a(v[0]&&v.at(-1)&&Number.isSafeInteger(lo)&&lo>=0);
    const m=new Map();
    v.forEach((n,i)=>{a(Number.isSafeInteger(n)&&n>=0);if(n)m.set(lo+i,n)});
    return m;
  }
  const sum=m=>[...m.values()].reduce((x,y)=>x+y,0);
  for(const cells of Object.values(doc.versions)){
    const ref=cells.reported;
    for(const key of modes){
      const q=cells[key];
      for(const k of ['runs','eligible','longest_s'])a(Number.isSafeInteger(q[k])&&q[k]>=0&&q[k]<=ref[k]);
      a.equal(q.runs,ref.runs);a(q.eligible<=q.runs);
      if(q.longest_s<D){
        a.equal(q.eligible,0);a.equal(q.confirmed,null);a.equal(q.area,null);a.equal(q.all_replies,null);continue;
      }
      a(q.eligible>0&&q.area[0]<=q.area[1]&&q.area[0]>=ref.area[0]&&q.area[1]<=ref.area[1]);
      a(q.area.length===2&&q.area.every(v=>Number.isSafeInteger(v)&&v>=0&&v<50000*D));
      for(const k of ['confirmed','all_replies']){
        const total=key==='reported'?union[k]:counts(ref[k]);
        for(const [t,n] of counts(q[k])){
          a(total.get(t)>=n);
          total.set(t,total.get(t)-n);
        }
      }
      const x=counts(q.confirmed),y=counts(q.all_replies);
      a.equal(sum(x),sum(y));a(sum(x)>=q.longest_s-D+q.eligible);
      let v=0;
      for(const k of [...new Set([...x.keys(),...y.keys()])].sort((x,y)=>y-x)){
        v+=(y.get(k)||0)-(x.get(k)||0);a(v>=0);
      }
    }
  }
}
if(require.main===module){
 if(process.argv[2]==='--fixtures'){
   const cases=JSON.parse(fs.readFileSync(0));
   for(const c of cases)a.deepEqual(scan(c.parts,c.width),c.result);
   console.log('Single process cases',cases.length);
 }else{
   const q=parse('single_process');validate(q);
   if(process.argv[2]){
     const load=p=>JSON.parse(Z.gunzipSync(fs.readFileSync(p)));
     const x=load(process.argv[2]),tail=load(process.argv[3]);
     require('./session_extension.cjs').recover(parse('session_extension'),x,tail);
     a.deepEqual(scan(x.parts.slice(0,-1).concat(tail.tail)),q.versions);
   }
   for(const key of ['reported','no_error']){
     const bad=structuredClone(q);bad.versions['2.22.7'][key].confirmed[1][0]++;
     a.throws(()=>validate(bad));
   }
   console.log('Single-process daily coverage OK',process.argv[2]?'raw replay':'aggregate');
 }
}
module.exports={scan,validate};
