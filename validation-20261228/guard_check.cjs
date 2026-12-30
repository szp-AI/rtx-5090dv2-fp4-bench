'use strict';
// Follow a stored component backwards to its producing instructions.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const prior=require('./placement_image.cjs'),u=require('./six_study.cjs');
const sha=v=>require('node:crypto').createHash('sha256').update(v).digest('hex');
const mma='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
const nop='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ';
const names=['original',...['both','or','xor'].flatMap(k=>[0,1,2,3].map(j=>k+'_'+j))];
function source(k){
 const [tag,n]=k.split('_');
 let x=prior.source(tag);
 if(tag!=='original')x=x.replace(/\(threadIdx\.x%32\)==0 && \(control&([12])u\)/g,
   (m,j)=>Number(j)&Number(n)?'(control&'+j+'u) && (threadIdx.x%32)==0':m);
 return x
}
function destination(t){
 const op=t.split(' ')[0];
 if(['LDCU.64','PLOP3.LUT','ULOP3.LUT','UMOV','USHF.L.U32'].includes(op))return [];
 a(/^(?:IMAD(?:\.SHL|\.WIDE)?\.U32|IMAD|IADD(?:\.64)?|MOV|LDC(?:\.64)?|LEA(?:\.HI(?:\.X)?)?|LOP3\.LUT|S2R|SHF\.R\.U32\.HI)$/.test(op),op);
 const x=t.match(/^\S+ (?:P\d+, )?R(Z|\d+),/);a(x,t);
 if(x[1]==='Z')return [];
 const i=Number(x[1]);
 return /WIDE|\.64/.test(op)?[i,i+1]:[i]
}
function trace(p){
 const {short,post}=p,inputs=[2,3,4,8,12,16,36];
 a.deepEqual(p.loads,inputs);a.equal(p.bytes.length,short.length*32);
 const nodes=[],moves=[],matrix=[];
 for(let j=0;j<short.length;j++){
   const t=short[j].replaceAll('.reuse','');
   if(t===nop)continue;
   let z=t.match(/^MOV R(\d+), R(\d+)$/);
   if(z){const d=+z[1],s=+z[2];nodes.push({j,d,s,w:1});moves.push([j,d,s]);continue}
   a(t.startsWith(mma));
   const b=t.slice(mma.length).split(', ');
   a(b.length===8&&b[6]==='URZ'&&b[7]==='0x0');
   const [d,l,r,c,h,v]=b.slice(0,6).map(s=>{a(/^R(\d+|Z)$/.test(s));return s==='RZ'?-1:Number(s.slice(1))});
   a(d>=0&&d%4===0&&[12,16].includes(l)&&[4,8].includes(r));
   const cell=(l-12)/2+(r-4)/4;
   const n=matrix.length;matrix.push([j,d,cell,c]);
   nodes.push({j,d,w:4,l,r,c,h,v,cell,n});
 }
 function prev(reg,before){
   for(let j=nodes.length-1;j>=0;j--){
     const x=nodes[j];
     if(x.j>=before||reg<x.d||reg>=x.d+x.w)continue;
     if(x.w===1)return prev(x.s,x.j);
     return [x,reg-x.d]
   }
   a([2,3,36].includes(reg)||reg>=4&&reg<20);
   return reg
 }
 for(const x of nodes)if(x.w===4){
   for(const i of [x.l,x.r])for(let h=0;h<4;h++)a.equal(prev(i+h,x.j),i+h);
   a.equal(prev(x.h,x.j),x.cell<2?2:36);a.equal(prev(x.h+1,x.j),3);a.equal(prev(x.v,x.j),3)
 }
 const used=matrix.map(()=>0),provenance=[];
 for(let pos=0;pos<post.length;pos++){
   const s=post[pos];if(!s.startsWith('STG.E '))continue;
   const m=s.match(/, R(\d+)$/);a(m);
   const reg=+m[1];
   for(let i=pos-1;i>=0;i--)if(!post[i].startsWith('STG.E '))a(!destination(post[i]).includes(reg));
   const [last,h]=prev(reg,Infinity);a(last.c>=0);
   const [first,j]=prev(last.c+h,last.j);
   a.equal(first.c,-1);a(first.n<last.n);a.equal(first.cell,last.cell);a.equal(j,h);
   provenance.push([last.cell,h,reg,first.n,last.n]);
   for(const n of [first.n,last.n]){a(!(used[n]&(1<<h)));used[n]|=1<<h}
 }
 provenance.sort((x,y)=>4*(x[0]-y[0])+x[1]-y[1]);
 a.equal(provenance.length,16);provenance.forEach((x,i)=>a.equal(x[0]*4+x[1],i));
 return {matrix,moves,used,provenance}
}
function raw(k,row){
 const [unit,r,blob,t]=row;
 a.equal(source(k),unit);a.equal(sha(unit),r.source);
 const b=Buffer.from(blob,'base64'),entry=k==='original'?'orbit':'trace_orbit';
 a.equal(r.entry,entry);a.equal(sha(b),r.image);
 const c=u.section(b,entry),v=u.unpack(t,c,entry);a.equal(sha(c),r.text);
 const idx=re=>v.flatMap((s,j)=>re.test(s)?[j]:[]);
 const jumps=idx(/^BRA\.U UP0, /);a.equal(jumps.length,1);
 const end=jumps[0]+1,x=Number(v[end-1].split(', ')[1])/16;
 a.equal(x*16,r.loop.start);a.equal((end-1)*16,r.loop.end);
 const loop=v.slice(x,end);a.equal(loop.filter(t=>t.startsWith(mma)).length,256);
 const join=v.indexOf('BRA 0x'+(end*16).toString(16));
 const split=v.findIndex(t=>/^@P[01] BRA /.test(t)&&Number(t.split(' ').at(-1))===(join+1)*16);
 a(split>0&&split<join&&join<x);
 const begin=split+1,short=v.slice(begin,join);
 const stores=idx(/^STG\.E /);a.equal(stores.length,16);
 const post=v.slice(end,stores.at(-1)+1);
 a.equal(idx(/^OMMA\./).length,256+short.filter(z=>z.startsWith(mma)).length);
 const sm=idx(/, SR_VIRTUALSMID$/),clk=idx(/, SR_GLOBALTIMERLO$/),memo=idx(/^STG\.E\.128 /);
 a.equal(sm.length,clk.length);a.equal(clk.length,memo.length);
 const stamps=sm.map((i,j)=>[i,clk[j],memo[j]]);
 for(const [i,j,h]of stamps)a(i<j&&j<h&&(h<split||i>stores.at(-1)));
 const ll={};
 for(const i of idx(/^LDG\./)){
    a(i<split);const s=v[i];
    const m=s.match(/ R(\d+), desc\[UR\d+\]\[R(\d+)\.64(?:\+(0x[0-9a-f]+))?\]$/);
    a(m);const reg=+m[1];a(!(reg in ll));ll[reg]=+m[2];
    a.equal(s.includes('.128.'),[4,8,12,16].includes(reg));
    a.equal(Number(m[3]||0),({36:4,3:32,8:512,16:512})[reg]||0);
 }
 a(ll[2]===ll[36]&&ll[4]===ll[8]&&ll[12]===ll[16]);
 const part={loads:Object.keys(ll).map(Number),begin,short,post,stamps,bytes:c.subarray(begin*16,join*16).toString('hex')};
 return {part,check:trace(part),image:r.image,source:r.source,ptx:r.ptx,text:r.text,stats:r.stats,pc:x*16,
     loop:sha(c.subarray(x*16,end*16)),length:end-x,local:['LDL','STL'].map(z=>loop.filter(t=>t.startsWith(z)).length)}
}
function verify(q,cache){
 a.equal(q.format,'guard-1');a.equal(q.gpu_runs,0);a.equal(q.qualified,null);
 const ref=JSON.parse(fs.readFileSync(path.join(__dirname,'placement_image.json'))).images;
 const images=q.images,start=images.original;
 const folder=cache?u.read(cache):null;
 a.deepEqual(Object.keys(images).sort(),names.slice().sort());
 if(folder)a.deepEqual(Object.keys(folder).sort(),names.slice().sort());
 const unique=property=>new Set(Object.values(images).map(v=>v[property])).size;
 a.equal(unique('image'),7);a.equal(unique('ptx'),10);a.equal(unique('source'),13);
 for(const k of names){
   const item=images[k],p=item.part,[tag,n]=k.split('_');
   const twin=k==='original'||(+n%2===1),spill=!twin&&tag!=='both';
   if(folder)a.deepEqual(raw(k,folder[k]),item);
   a.equal(sha(source(k)),item.source);
   a.deepEqual(trace(p),item.check);a.equal(p.stamps.length,k==='original'?0:2);
   if(k==='original'||n==='0')for(const m of ['source','image','ptx','text','loop','stats','length','local'])a.deepEqual(item[m],ref[tag][m]);
   if(k!=='original')a.equal(images[tag+'_'+(+n^2)].image,item.image);
   a.equal(item.loop,ref[spill?'or':'original'].loop);
   a.deepEqual(item.stats,spill?[40,8,24,24]:[40,0,0,0]);
   a.deepEqual(item.local,spill?[6,3]:[0,0]);a.equal(item.length,spill?314:263);
   if(twin){
     a.deepEqual(p.short,start.part.short);a.deepEqual(item.check,start.check);
     a.deepEqual(item.check.used,Array(8).fill(15));
     const A=Buffer.from(start.part.bytes,'hex'),B=Buffer.from(p.bytes,'hex');
     a.deepEqual([...A].flatMap((v,i)=>v!==B[i]?[i]:[]),k==='original'?[]:[30,31,46,62,63]);
   }else{
     const want=Array(9).fill(15);want[0]=1;want[spill?5:1]=14;a.deepEqual(item.check.used,want);
   }
 }
 a.equal(source('both_3'),fs.readFileSync(path.join(__dirname,'guard_trace.cu'),'ascii').replaceAll('\r\n','\n'));
 for(let control=4;control<=65535;control++){
    const base=(control<<16)>>>0;
    a.equal(base,65536*control);a.equal(base&16383,0);
    for(const bit of [1,2])for(let lane=0;lane<32;lane++){
       const on=!!(control&bit);
       a.equal(!lane&&on,on&&!lane);
    }
 }
 for(let slot=0;slot<16320;slot++)a.equal(slot&0xffff0000,0);
}
if(require.main===module){
 verify(u.read(path.join(__dirname,'guard.json.gz')),process.argv[2]);
 console.log('Reverse graph and thirteen source cases checked. No device use.');
}
module.exports={raw,trace,verify,source};
