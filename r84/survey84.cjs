'use strict';
// Rebuild the design and unit source from the published template.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),a=require('node:assert/strict'),crypto=require('node:crypto');
const read=k=>fs.readFileSync(path.join(__dirname,k));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
function* plan(){
 for(const [kind,n] of [['classic',8],['running',7],['temporary',7]]){
   for(let o=0;o<n;o++)for(let stride=1;stride<n;stride++){
      const seq=Array.from({length:n},(_,k)=>(o+k*stride)%n);
      if(new Set(seq).size!==n)continue;
      for(let u=1;u<=2;u++)for(const b of (kind==='running'?[1]:[1,2]))for(const opt of ['-O1','-O3'])
        yield [kind,seq,u,b,opt];
   }
 }
}
const template=read('panel84.cuh').toString('ascii');
const terms=[['uu','plus(x0,x3)','plus(y0,y3)'],['uu','plus(x2,x3)','y0'],['us','x0','minus8(y1,y3)'],
 ['us','x3','minus8(y2,y0)'],['uu','plus(x0,x1)','y3'],['su','minus8(x2,x0)','plus(y0,y1)'],['su','minus8(x1,x3)','plus(y2,y3)']];
function unit([kind,seq,u,b]){
 const temp=kind==='temporary',persist=kind==='running',lines=temp?['X v[7]={};']:[];
 for(const ix of seq){
    if(kind==='classic'){
      const row=ix>>2,col=(ix>>1)&1,k=ix&1;
      lines.push('uu(sums['+(ix>>1)+'][j],x'+(2*row+k)+',y'+(2*k+col)+');');
    }else{
      const [op,x,y]=terms[ix];
      lines.push(op+'('+(temp?'v['+ix+']':'sums['+ix+'][j]')+','+x+','+y+');');
    }
 }
 if(temp)for(const [index,t] of ['plus(plus(v[0],v[3]),minus32(v[6],v[4]))','plus(v[2],v[4])',
      'plus(v[1],v[3])','plus(minus32(v[0],v[1]),plus(v[2],v[5]))'].entries())
    lines.push('sums['+index+'][j]=plus(sums['+index+'][j],'+t+');');
 const headers='#define TERMCOUNT '+(persist?7:4)+'\n#define SEVEN '+Number(persist)+'\n';
 return headers+template.replace('BODY84',lines.join('\n'+' '.repeat(16)))
       .replace('#pragma unroll 2','#pragma unroll '+u).replace('256,1)','256,'+b+')');
}
function volume(){
 const doc=JSON.parse(read('cases84.json'));
 const seeds='238672955 71245361 1892069471 3146124077 397801451 2905328329 920318381 3163240091 824726743'.split(' ');
 const hashes=new Set();
 const want={inputs:9,cases:doc.cases,matrix_prefixes:0,history_updates:0,packed:0,output_words:0,device:false};
 a.equal(doc.cases.length,9);
 for(const [i,q] of doc.cases.entries()){
    const steps=i===0?1:i===1?17:512,k=steps*128,m=160*17,n=256*10,w=m*n,fold=16*256*170;
    a.deepEqual(q,{seed:seeds[i],steps,k,sizes:[m*k,n*k,4*(w+fold)],buffer:q.buffer,unpacked:q.unpacked,
       mac:w*k,words:w+fold,checked_bytes:(m+n)*k,matrix_prefixes:w*steps,history_updates:fold*steps/16});
    for(const [list,len] of [[q.buffer,3],[q.unpacked,2]]){
       a.equal(list.length,len);
       for(let x of list){a.match(x,/^[a-f0-9]{64}$/);hashes.add(x);}
    }
    want.matrix_prefixes+=steps*w;want.history_updates+=steps*170*256;
    want.packed+=k*(m+n);want.output_words+=w+fold;
 }
 a.equal(hashes.size,45);a.deepEqual(doc,want);
 return {matrix:want.matrix_prefixes,history:want.history_updates};
}
function check(rows,note){
 const spec=[...plan()],seen=new Set();
 a.equal(spec.length,760);a.equal(rows.length,760);a.equal(note.entries,760);a.equal(note.device,false);
 for(const [i,q] of rows.entries()){
    const v=spec[i],[kind,,u,b,opt]=v;
    a.deepEqual(q.spec,v);a.equal(q.unit_sha256,sha(unit(v)));seen.add(q.unit_sha256);
    a.deepEqual(q.options,['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v','--ptxas-options='+opt,'-no-cache']);
    for(let k of ['ptx_sha256','cubin_sha256','text','loop'])a.match(q[k],/^[0-9a-f]{64}$/);
    for(let k of ['stack','local','stores','loads','slots','reg','sites','cubin_bytes','expanded','load64','load128'])
       a(Number.isSafeInteger(q[k])&&q[k]>=0);
    a.equal(q.stationary,!(q.stack||q.local||q.stores||q.loads));a(q.reg>0&&q.reg<=255&&q.reg*b<=256);
    a(q.slots*16<=q.cubin_bytes);
    a.equal(q.edges.length,3-u);
    const [l,h]=q.edges[0];let len=0;
    for(let [x,y] of q.edges){
       a(x>=l&&y<=h&&x<y&&y<q.slots*16&&x>=0&&x%16===0&&y%16===0);len+=1+(y-x)/16;
    }
    a.equal(q.sites,1+(h-l)/16);a.equal(q.expanded,len);
    const cnt=kind==='classic'?[80,0,0]:[30,20,20],forms=['U8.U8','U8.S8','S8.U8'];
    a.deepEqual(q.mma,Object.fromEntries(forms.map((f,j)=>['IMMA.16832.'+f,cnt[j]]).filter(v=>v[1])));
    a(q.expanded>=48+cnt.reduce((x,y)=>x+y));
 }
 a.equal(seen.size,380);
 const chosen=[],groups=[];
 const strata=[['classic',2],['classic',1],['running',1],['temporary',1],['temporary',2]];
 for(const [family,bound] of strata){
    const pile=rows.filter(q=>q.spec[0]===family&&q.spec[3]===bound),reg=pile.map(q=>q.reg);
    const matched=pile.filter(q=>q.load128===8&&q.load64===40);
    let ok=matched.filter(q=>q.stationary&&(bound===2?q.reg<=128:q.reg>128));
    groups.push({family,bound,entries:pile.length,registers:[Math.min(...reg),Math.max(...reg)],
       stationary:pile.filter(q=>q.stationary).length,eligible:ok.length,loops:new Set(pile.map(q=>q.loop)).size,
       images:new Set(pile.map(q=>q.cubin_sha256)).size,matched_loads:matched.length});
    if(groups.length===5)continue;
    for(const rank of ['expanded','slots','reg']){
       const key=Math.min(...ok.map(q=>q[rank]));ok=ok.filter(q=>q[rank]===key);
    }
    const v=ok[0],index=rows.indexOf(v),score=[v.expanded,v.slots,v.reg,index];
    const conventional_mac=2720*2560*65536,integer_mac=conventional_mac*(family==='classic'?1:7/8);
    const warp_mma=integer_mac/(16*8*32);
    a.equal(warp_mma,340*8*512*Object.values(v.mma).reduce((x,y)=>x+y));
    chosen.push({index,score,image:v.cubin_sha256,integer_mac,conventional_mac,warp_mma});
 }
 a.equal(new Set(chosen.map(q=>q.image)).size,4);
 a.deepEqual(note.groups,groups);a.deepEqual(note.chosen,chosen);
 return chosen.map(q=>q.index);
}
function main(){
 const raw=zlib.gunzipSync(read('catalog84.json.gz')),rows=JSON.parse(raw),note=JSON.parse(read('selection84.json'));
 a.equal(sha(raw),note.catalog_sha256);
 const files=['panel84.cuh','matrix84.py','build84.py','scan84.py','data84.py','cases84.json','proof84.cjs','proof84.py','choose84.py','witness84.json'];
 a.deepEqual(note.files,Object.fromEntries(files.map(k=>[k,sha(read(k))])));
 const selected=check(rows,note);
 console.log('CPU comparison counts',volume(),'compile records',rows.length,'chosen',selected);
}
if(require.main===module)main();
module.exports={check,volume,plan,unit};
