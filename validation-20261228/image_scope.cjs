'use strict';
// Read every instruction word from the listing first, then locate that byte
// string within the sealed file. Independently inspect the ELF section table.
const fs=require('node:fs'),P=require('node:path'),a=require('node:assert/strict'),Z=require('node:zlib'),H=require('node:crypto');
const digest=b=>H.createHash('sha256').update(b).digest('hex');
const paths='842ecc2ead1ad127c375099d817ce2134f92fe4a18e047e80df4890dbc0c1f3a';
const columns=['representative','members','printed_loop','loop_bytes','main_bytes','main_without_loop','check_bytes'];
const pairs=[[0,2],[21,23],[0,21],[2,23],[0,10],[0,150],[21,150]];
const count=(map,k)=>{map[k]=(map[k]||0)+1};
function inspect(data,listing,ref){
  a.equal(data.length,ref.cubin_bytes);a.equal(digest(data),ref.cubin_sha256);
  a.equal(data.subarray(0,8).toString('hex'),'7f454c4602010141');
  a.equal(data.readUInt32LE(16),0x00be0002);a.equal(data.readUInt32LE(48),0x06007802);
  const s=listing.toString('ascii');
  a.deepEqual([...s.matchAll(/Function *: *(\w+)/g)].map(x=>x[1]),['orbit']);
  a.deepEqual([...s.matchAll(/\.target\s+(\w+)/g)].map(x=>x[1]),['sm_120a']);
  const ops=[],chunks=[];
  for(const raw of s.split('\n')){
     const instruction=raw.match(/\/\*([0-9a-f]+)\*\/\s*([^;]*);/);
     if(instruction){a.equal(parseInt(instruction[1],16),ops.length*16);ops.push(instruction[2].trim())}
     const word=raw.match(/\/\* 0x([a-f0-9]{16}) \*\//);
     if(word)chunks.push(Buffer.from(word[1],'hex').reverse());
  }
  const text=Buffer.concat(chunks),entry=data.indexOf(text);
  a(ops.length===ref.count&&text.length===16*ops.length&&entry>0&&entry===data.lastIndexOf(text));
  a.equal(digest(ops.join('\n')),ref.full);
  const start=Number(data.readBigUInt64LE(40)),n=data.readUInt16LE(60),map=data.readUInt16LE(62);
  const row=(i,j)=>Number(data.readBigUInt64LE(start+64*i+j));
  a(n<=64&&n>map&&map>0&&data.readUInt16LE(58)===64&&start+64*n<=data.length);
  const at=row(map,24);let exec=0,aux;
  for(let i=0;i<n;i++){
    const p=at+data.readUInt32LE(start+64*i),end=data.indexOf(0,p);
    a(end>=p&&end<at+row(map,32));
    const name=data.toString('ascii',p,end),pos=row(i,24),sz=row(i,32);
    if(row(i,8)&4){
      exec++;a.equal(name,'.text.orbit');a.equal(pos,entry);a.equal(sz,text.length);
    }
    if(name==='.nv.capmerc.text.orbit'){a(!aux&&pos+sz<=data.length);aux=[pos,pos+sz]}
  }
  a.equal(exec,1);a(aux);
  const lo=ref.loop.start,hi=ref.loop.end+16;
  const inner=ops.slice(lo/16,hi/16);
  a.equal(digest(inner.join('\n')),ref.body);
  a.equal(inner.filter(t=>t.startsWith('OMMA.')).length,256);
  a.equal(ops[41],'LDC R37, c[0x0][0x398]');
  a.deepEqual(ops.slice(42,46),['ISETP.NE.U32.AND P0, PT, R37, 0x8000, PT','@!P0 BRA 0x2e0',
                              'ISETP.NE.U32.AND P0, PT, R37, 0x1, PT','@P0 EXIT']);
  a.equal(ops[62],ops[44]);a(!/\bR37\b/.test(ops.slice(46,62).join(' ')));
  const marker=ops.findIndex((v,i)=>i>62&&v.startsWith('@P0 BRA '));
  a(marker>62&&!/\bP0\b/.test(ops.slice(63,marker).join(' ')));
  const left=(1+marker)*16,right=parseInt(ops[marker].split(' ').at(-1),16);
  a(left<right&&right<lo);
  a.equal(ops[right/16-1],'BRA 0x'+hi.toString(16));a.equal(ops[hi/16-1],'BRA.U UP0, 0x'+lo.toString(16));
  a.equal(ops.slice(left/16,right/16).filter(s=>s.startsWith('OMMA.')).length,16);
  a.equal(ops.slice(63,lo/16).filter(s=>s.includes('BRA')).length,2);
  const skip=(flag1,flag2)=>Buffer.concat([text.subarray(0,left),flag1?Buffer.alloc(0):text.subarray(left,right),
    flag2?Buffer.alloc(0):text.subarray(right,lo),text.subarray(hi)]);
  const keys=[ref.body,digest(text.subarray(lo,hi)),digest(Buffer.concat([text.subarray(0,left),text.subarray(right)])),
              digest(skip(true,false)),digest(skip(false,true))];
  return {data,entry,text,ops,bounds:[left,right,lo,hi],aux,keys};
}
function difference(x,y){
  a.equal(x.entry,y.entry);a.equal(x.data.length,y.data.length);a.equal(x.text.length,y.text.length);
  a.deepEqual(x.aux,y.aux);a.deepEqual(x.bounds,y.bounds);
  const [l,r,b,e]=x.bounds;
  const bytes=[],counts={},opcodes={},inside=[],tally={};
  let changed=0;
  for(let j=0;j<x.data.length;j++)if(x.data[j]!==y.data[j])bytes.push([j,x.data[j],y.data[j]]);
  for(let p=0;p<x.text.length;p+=16){
     if(x.text.subarray(p,p+16).equals(y.text.subarray(p,p+16)))continue;
     const label=x.ops[p/16].split(/[. ]/)[0];
     a.equal(label,y.ops[p/16].split(/[. ]/)[0]);
     count(opcodes,label);changed++;
     const name=p<l?'prefix':p<r?'layout':p<b?'main_init':p<e?'loop':'write';
     for(let i=0;i<16;i++){
       const old=x.text[p+i],value=y.text[p+i];
       if(old===value)continue;
       count(counts,name);count(tally,JSON.stringify([name,i,old,value]));
       if(name==='loop')inside.push([p-b,i,old,value]);
     }
  }
  counts.other_section=bytes.filter(([p])=>p>=x.aux[0]&&p<x.aux[1]).length;
  a.equal(bytes.length,Object.values(counts).reduce((x,y)=>x+y));
  const kinds=Object.entries(tally).map(([k,n])=>JSON.parse(k).concat(n));
  kinds.sort((x,y)=>x[0]!==y[0]?(x[0]<y[0]?-1:1):x[1]-y[1]||x[2]-y[2]||x[3]-y[3]);
  return [bytes,{bytes:bytes.length,text_instructions:changed,counts,opcodes,loop_changes_sha:digest(JSON.stringify(inside)),kinds}];
}
// Recover matrix registers and hints from the printed instructions, separate
// from the numeric trace in the R82 catalog.
function profile(img,ref){
  const [lo,hi]=img.bounds.slice(2).map(n=>n/16);
  const parts=[],prev=new Map(),gaps=[],spans=[],hints=[0,0,0,0,0];
  let renames=0;
  const row=img.ops.slice(lo,hi);
  for(let k=0;k<row.length;k++){
    if(!row[k].startsWith('OMMA.'))continue;
    const v=row[k].split(' ').slice(1,7);
    const t=v.map(s=>Number(s.match(/^R(\d+)(?:\.reuse)?,/)[1]));
    const mask=v.reduce((x,r,i)=>x|(r.includes('.reuse')?1<<i:0),0);t.push(mask);
    for(let i=0;i<5;i++)hints[i]+=(mask>>(i+1))&1;
    if(t[0]!==t[3])renames++;
    parts.push([k,t]);
  }
  a.deepEqual(hints,ref.uses);
  a.equal(parts.length,256);
  for(let k=0;k<512;k++){
    const [s,r]=parts[k%256],index=s+(k>=256?row.length:0),pair=r[1]*256+r[2];
    if(k>=256){const [i,j]=prev.get(pair);gaps.push(k-i);spans.push(index-j)}
    prev.set(pair,[k,index]);
  }
  a.equal(prev.size,8);a(gaps.reduce((v,w)=>v+w)===2048);
  a.equal(ref.stack+ref.loads+ref.stores+ref.local,0);
  const adj=i=>parts.filter((v,k)=>v[1][i]===parts[(k+255)%256][1][i]).length;
  const key=JSON.stringify([ref.case[0],ref.registers,row.length,renames,adj(1),hints[0],...hints.slice(2),
    gaps.sort((v,w)=>v-w),spans.sort((v,w)=>v-w)]);
  return {key,adj:adj(2),h:hints[1],parts};
}
function audit(rows,all,refs){
  const groups=[],pairs=[];
  for(const height of [2,4]){
    const local=rows.filter(r=>refs[r[0]][0].case[0]===height);
    const classes=[2,3,4,5,6].map(i=>new Set(local.map(r=>r[i])).size);
    const stats={rows:height,orders:local.reduce((x,r)=>x+r[1],0),files:local.length,classes,
      equal_profile:0,equal_exterior:0,equal_both:0,different_adjacency:0};
    const prev=[];
    for(const [j,,label,loop,main,out] of local){
      a(label===loop&&loop===main);if(j!==main)continue;
      const y=all[j],r=profile(y,refs[j][0]);
      for(const [i,outer,x,l] of prev){
        if(l.key===r.key)stats.equal_profile++;
        if(outer!==out||x.bounds.some((v,t)=>v!==y.bounds[t]))continue;
        stats.equal_exterior++;
        if(l.key!==r.key)continue;
        stats.equal_both++;
        if(l.adj===r.adj)continue;
        stats.different_adjacency++;
        const changes=Array(7).fill(0),points=new Set(),fields=new Set();
        for(let k=0;k<256;k++){
          const [s,v]=l.parts[k],[t,w]=r.parts[k];a.equal(s,t);
          a([0,4].includes(v[6]^w[6]));
          v.forEach((z,t)=>{if(z!==w[t])changes[t]++});
        }
        a.deepEqual(changes.slice(0,6),[64,0,64,64,0,0]);
        for(let k=x.bounds[2];k<x.bounds[3];k++)if(x.text[k]!==y.text[k]){
          const pc=k>>4;points.add(pc);fields.add(k&15);a(x.ops[pc].startsWith('OMMA.'));
        }
        a.deepEqual(fields,new Set([2,4,8,15]));
        pairs.push([i,j,l.adj,r.adj,l.h,r.h,points.size,changes[6]]);
      }
      prev.push([j,out,y,r]);
    }
    groups.push(stats);
  }
  const columns=['left','right','B_left','B_right','reuse_left','reuse_right','changed_slots','changed_reuse'];
  return {columns,groups,pairs:pairs.sort((s,t)=>s[0]-t[0]||s[1]-t[1])};
}
function generate(source,folder){
  const cat=fs.readFileSync(source);a.equal(digest(cat),paths);
  const cur=JSON.parse(Z.gunzipSync(cat));a.equal(cur.length,1680);
  const raw=fs.statSync(folder).isDirectory()?null:JSON.parse(Z.gunzipSync(fs.readFileSync(folder)));
  const packet=i=>raw?raw[i].map(s=>Buffer.from(s,'base64')):['cubin','txt'].map(t=>fs.readFileSync(P.join(folder,i+'.'+t)));
  const by=new Map(),full={},specs={},counts={},seen=Array.from({length:5},()=>new Map()),groups=[];
  for(let i=cur.length-1;i>=0;i--){const hash=cur[i][0].cubin_sha256;by.set(hash,i);count(counts,hash)}
  const shapes=new Map();a.equal(by.size,321);
  for(const i of [...by.values()].sort((x,y)=>x-y)){
    const q=cur[i][0],x=inspect(...packet(i),q),k=x.bounds.join(',');
    const r=x.keys.map((hash,j)=>{if(!seen[j].has(hash))seen[j].set(hash,i);return seen[j].get(hash)});
    groups.push([i,counts[q.cubin_sha256],...r]);shapes.set(k,(shapes.get(k)||0)+1);
    if(pairs.flat().includes(i)||r[2]===i)full[i]=x;
  }
  const contrasts={},mods={};
  for(const [i,j] of pairs){const k=i+'-'+j;[mods[k],contrasts[k]]=difference(full[i],full[j])}
  a.deepEqual(mods['0-2'],mods['21-23']);a.deepEqual(mods['0-21'],mods['2-23']);
  const set=new Set(mods['0-2'].map(x=>x[0]));a(mods['0-21'].every(x=>!set.has(x[0])));
  const sizes=[...shapes].map(([s,n])=>s.split(',').map(Number).concat(n)).sort((x,y)=>x[0]-y[0]||x[1]-y[1]||x[2]-y[2]||x[3]-y[3]);
  return {schema:'r82-full-images-1',source:paths,columns,groups,matching:audit(groups,full,cur),shapes:sizes,pairs:contrasts,
          identical_full_edits:true,disjoint_edits:true,device_run:null,throughput:null};
}
module.exports={inspect,generate,difference,profile};
if(require.main===module){
  a.equal(process.argv.length,4);
  const actual=generate(process.argv[2],process.argv[3]);
  const expected=JSON.parse(fs.readFileSync(P.join(__dirname,'image_scope.json')));
  a.deepEqual(actual,expected);
  console.log('OK Node: 321 files and full instruction streams, 12 matched comparisons, no timing');
}
