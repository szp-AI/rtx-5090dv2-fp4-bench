'use strict';
// Independent inverse placement, numeric instruction replay, and circular distances.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),
      a=require('node:assert/strict'),{createHash}=require('node:crypto');
const here=__dirname,home=path.dirname(here);
const root=fs.existsSync(path.join(home,'r61','q0.cu'))?home:path.join(home,'release');
const read=f=>fs.readFileSync(path.join(here,f));
const sha=x=>createHash('sha256').update(x).digest('hex');
const json=f=>JSON.parse(f.endsWith('.gz')?zlib.gunzipSync(read(f)):read(f));
const sort=(xs)=>[...xs].sort((a,b)=>a-b);
const ids=n=>Array.from({length:n},(_,i)=>i);
const counts=xs=>{
    let map=new Map();
    for(let k of xs)map.set(k,(map.get(k)||0)+1);
    return sort(map.keys()).map(k=>[k,map.get(k)]);
};
function owners(r){
    const c=8/r,one=Buffer.alloc(8192*16),off=Buffer.alloc(510*16),used=new Set();
    for(const i of ids(8192)){
        const X=i&63,Y=i>>6,x=X>>3,y=Y>>4;
        const w=Math.floor(y/r)*(8/c)+Math.floor(x/c),j=y%r*c+x%c;
        const l=4*(Y&7)+((X&7)>>1),h=((Y&8)>>2)+(X&1);
        const s=w*1024+j*128+l*4+h;
        a(s>=0&&s<8192&&!used.has(s));used.add(s);
        [w,j,l,h,32*y+l,256+32*x+l,y,8].forEach((q,j)=>one.writeUInt16LE(q,16*i+2*j));
    }
    for(let i=0;i<510;i++)[8,1536,9,8192].forEach((n,k)=>off.writeUInt32LE(i*n,16*i+4*k));
    return {one_tile:sha(one),offsets:sha(off),locations:510*used.size};
}
function replay(q,rows){
    const [r,kind,u,cap,flag]=q.case,N=q.registers,k=q.loop;
    a([2,4].includes(r)&&[8,16,32,64].includes(u)&&[0,3].includes(cap));
    a(['-O1','-O3'].includes(flag)&&N>0&&N<=255);
    a.deepEqual(q.options,['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v','--ptxas-options='+flag,'-no-cache']);
    for(const f of ['local','stores','loads','stack'])a.equal(q[f],0);
    for(const f of ['ptx_sha256','unit_sha256','cubin_sha256','body','full'])a.match(q[f],/^[0-9a-f]{64}$/);
    const ctr=['@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
        'UIADD3 UR4, UPT, UPT, UR4, 0x'+u.toString(16)+', URZ',
        'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT','BRA.U UP0, 0x'+k.start.toString(16)];
    const ops=[],other=[],controls=[],meta=new Set(),panels=new Set(),dest=new Set(),writes=new Set();
    const hints=[0,0,0,0,0],om='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ';
    let mm=0,moves=0;
    a.equal(rows.length,k.count);a.equal(k.end-k.start,16*(rows.length-1));
    for(const row of rows){
        a(row.every(x=>Number.isInteger(x)&&x>=0));
        let s;
        if(row.length===1){
            a(row[0]<=3);controls.push(row[0]);s=ctr[row[0]];
        }else{
            const mask=row.at(-1);
            a(mask>=0&&mask%2===0&&mask<2**(row.length-1));
            const fields=row.slice(0,-1);
            a(fields.every(x=>x<N));
            const rs=fields.map((v,i)=>'R'+v+((mask>>i)&1?'.reuse':'')).join(', ');
            if(row.length===3){
                s='MOV '+rs;moves++;writes.add(row[0]);
            }else{
                a.equal(row.length,7);
                const [d,p,q,c,m,l]=row;
                a([d,p,q,c].every(x=>x%4===0&&x+3<N)&&m+1<N);
                for(let j=0;j<4;j++){panels.add(p+j);panels.add(q+j);writes.add(d+j);}
                dest.add(d);
                for(let j=0;j<5;j++)hints[j]+=(mask>>(j+1))&1;
                s=om+rs+', URZ, 0x0';mm++;
            }
        }
        ops.push(s);
        if(row.length!==7)other.push(s);
    }
    a.equal(sha(ops.join('\n')),q.body);
    a.deepEqual([...new Set(other)].sort(),q.others);
    a.equal(moves,q.movement);a.deepEqual(hints,q.uses);
    a.deepEqual(controls.filter(x=>x!==0),[1,2,3]);a.deepEqual(rows.at(-1),[3]);
    a.equal(controls.length-3,k.pads);a.equal(moves+3,k.other);
    a.deepEqual(sort(dest),k.destinations);a.equal(mm,8*u);a.equal(mm,k.mma);
    a.equal(panels.size,24);for(const n of panels)a(!writes.has(n));
    // Negative integers are original register identities. Positive integers are
    // newly generated component IDs. Propagate them through three loop trips.
    const regs=ids(N).map(n=>-1-n),A=new Map(),B=new Set(),base=new Map();
    const last=new Map(),places=new Map(),times=new Map(),scale=new Set(),pairs=[];
    let serial=0,renames=0;
    for(let t=0;t<3;t++){
        for(let ix=0;ix<rows.length;ix++){
            let [d,p,q,c,m,l]=rows[ix];
            if(rows[ix].length===1)continue;
            if(rows[ix].length===3){regs[d]=regs[p];continue;}
            a(regs[m]<0&&regs[l]<0&&regs[m+1]===regs[l]);
            if(A.has(p))a.equal(A.get(p),regs[m]);else A.set(p,regs[m]);
            B.add(q);scale.add(regs[l]);meta.add(regs[m]);
            const key=256*p+q;
            if(!base.has(key)){
                a(t===0);base.set(key,c);places.set(key,[]);times.set(key,[]);
                last.set(key,-1-c);
            }
            const prev=last.get(key);
            for(let j=0;j<4;j++)a.equal(regs[c+j],prev<0?prev-j:prev+j);
            last.set(key,serial+=4);
            for(let j=0;j<4;j++)regs[d+j]=serial+j;
            if(!t){places.get(key).push(pairs.length);times.get(key).push(ix);pairs.push([p,q]);renames+=+(d!==c);}
        }
        for(const [key,c] of base)for(let j=0;j<4;j++)a.equal(regs[c+j],last.get(key)+j);
    }
    a.equal(A.size,r);a.equal(B.size,8/r);a.equal(scale.size,1);a.equal(meta.size,r);
    for(const v of meta)a(!scale.has(v));
    for(const v of [...scale,...meta])a(!panels.has(-1-v));
    a.equal(base.size,8);a.equal(new Set(base.values()).size,8);
    for(const p of base.values())for(let r=p;r<p+4;r++)a(!meta.has(-1-r)&&!scale.has(-1-r)&&!panels.has(r));
    const round=(groups,n)=>{
        const z=[];
        for(const g of groups.values()){
            a.equal(g.length,u);
            for(let j=0;j<u;j++)z.push((n+g[j]-g[(j+u-1)%u])%n);
        }
        a.equal(z.reduce((a,b)=>a+b,0),8*n);
        return z;
    };
    const g=round(places,mm),s=round(times,rows.length);
    const adjacent=[0,1].map(i=>pairs.filter((x,j)=>x[i]===pairs[(j+1)%mm][i]).length);
    return {chains:8,ops:mm,renames,adjacent,distance:counts(g),slots:counts(s),
        shortest:Math.min(...g),longest:Math.max(...g),under5:g.filter(x=>x<=4).length,hints};
}
function baseAudit(){
    const cat=json('catalog82.json'),flow=json('flow82.json'),raw=json('core82.json.gz');
    a.equal(cat.length,96);a.equal(raw.length,96);
    const trace=[],choice={};let ix=0;
    for(let r of [2,4])for(let m of 'hvx')for(let n of [8,16,32,64])for(let k of [0,3])for(let f of ['-O1','-O3']){
        const q=cat[ix];
        a.deepEqual(q.case,[r,m,n,k,f]);
        trace.push(replay(q,raw[ix]));
        if(n===32&&k===3&&f==='-O3')choice['m'+r+m]=ix;
        ix++;
    }
    for(let k of ['body','cubin_sha256','unit_sha256'])a.equal(new Set(cat.map(q=>q[k])).size,k==='unit_sha256'?48:96);
    const catalog=sha(read('catalog82.json')),stream=sha(read('core82.json.gz'));
    a.equal(catalog,'1ab7ddf66408d2866d4e9a5112a55f8ea86fbb1f2cc57c114e2e5de88011a761');
    a.equal(stream,'c447b492fcf75b21915ca7ba4b4d3556a60f94e0f3219e25e167671181a1af8f');
    a.deepEqual(flow,{trace,choice,stream,catalog,arms:96,slots:raw.reduce((s,x)=>s+x.length,0),
        bases:[2,4].map(owners),device:false,chains:8*96});
    return {cat,flow};
}
const ref=fs.readFileSync(path.join(root,'r61','q0.cu'));
const pre=ref.toString('ascii').split('__device__ __forceinline__ void qop(')[0];
function baseline(r,m){
    const c=8/r;
    return ids(8).map(n=>{
        const x=n%c,y=n/c|0,j=n%r,i=n/r|0,l=n&1,h=((n>>1)+2*l)%4;
        if(m==='h')return y*c+(y%2?c-1-x:x);
        if(m==='v')return i+(i%2?r-1-j:j)*c;
        a.equal(m,'x');return r===2?l*4+h:h*2+l;
    });
}
function source(q,route){
    const [r,m,u,k]=q.case,c=8/r,s=8/c;
    a.deepEqual(sort(route),ids(8));
    const calls=route.map(j=>'        op(acc['+j+'],a'+Math.floor(j/c)+',b'+(j%c)+',m'+Math.floor(j/c)+',sf,sf);');
    const lines=[pre,
        'extern "C" __global__ __launch_bounds__('+(k?'256,3':'256')+') void orbit(',
        '    const Q *__restrict__ panels,const u *__restrict__ desc,',
        '    float *__restrict__ out,unsigned n){',
        '    if((blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256) ||',
        '       blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 ||',
        '       gridDim.x!=(130560u/blockDim.x) || (n!=1 && n!=32768))return;',
        '    const unsigned warp=(blockIdx.x*blockDim.x+threadIdx.x)>>5;',
        '    const unsigned w=warp&7,l=threadIdx.x&31, tile=warp>>3;',
        '    const unsigned row=(w/'+s+')*'+r+', col=(w%'+s+')*'+c+';',
        '    panels+=tile*3*16*32;desc+=tile*9;out+=tile*8192;',
        '    const u sf=desc[8];',
        '    float acc[8][4]={};'];
    for(const i of ids(r)){
        lines.push('    const Q a'+i+'=panels[(row+'+i+')*32+l];');
        lines.push('    const u m'+i+'=desc[row+'+i+'];');
    }
    for(const i of ids(c))lines.push('    const Q b'+i+'=panels[(8+col+'+i+')*32+l];');
    lines.push('    if(n==1){',...calls,...calls,'    }else{',
        '    #pragma unroll '+u,'    for(unsigned k=0;k<65536u;++k){',...calls,'    }','    }',
        '    #pragma unroll','    for(unsigned j=0;j<8;++j){',
        '        unsigned y=16*(row+j/'+c+')+l/4,x=8*(col+j%'+c+')+2*(l&3);',
        '        #pragma unroll',
        '        for(unsigned h=0;h<4;++h)out[(y+8*(h>>1))*64+x+(h&1)]=acc[j][h];',
        '    }','}','');
    a.equal(sha(lines.join('\n')),q.unit_sha256);
}
function representatives(r){
    const c=8/r,out=[];
    function extend(arr,rs,cs,used){
        if(arr.length===8){out.push(arr);return;}
        for(let e=0;e<8;e++)if(!(used>>e&1)){
            const i=(e/c)|0,j=e%c;
            if(i<=rs&&j<=cs)extend(arr.concat(e),Math.max(rs,i+1),Math.max(cs,j+1),used|1<<e);
        }
    }
    extend([],0,0,0);a.equal(out.length,840);return out;
}
function metrics(w,q){
    const vals=w.distance;
    function total(fn){return vals.reduce((p,[n,t])=>p+fn(n)*t,0);}
    return {adj:w.adjacent,short:w.under5,gap:w.shortest,maxgap:w.longest,
        below8:total(n=>+(n<8)),dev:total(n=>Math.abs(8-n)),sq:total(n=>(n-8)**2),
        other:q.loop.count-q.loop.mma,renames:w.renames,first:w.slots[0][0],hints:w.hints};
}
function entry(q,w,route,i){
    source(q,route);
    return {i,r:q.case[0],route,cubin:q.cubin_sha256,body:q.body,src:q.unit_sha256,
        regs:q.registers,code:q.count,...metrics(w,q)};
}
function compare(x,y){
    a.equal(x.length,y.length);
    for(let k=0;k<x.length;k++)if(x[k]!==y[k])return x[k]-y[k];
    return 0;
}
function select(sub){
    // Directly enumerate admissible ordered pairs, without a grouping lookup.
    let best=null,lo,hi;
    for(let x of sub)for(let y of sub){
        if(x.adj[1]>=y.adj[1]||x.body===y.body||x.adj[0]!==y.adj[0])continue;
        if(x.regs!==y.regs||x.other!==y.other||x.renames!==y.renames||x.gap!==y.gap||x.maxgap!==y.maxgap||
           x.short!==y.short||x.dev!==y.dev||x.sq!==y.sq||x.below8!==y.below8||x.first!==y.first)continue;
        if([0,2,3,4].some(k=>x.hints[k]!==y.hints[k]))continue;
        const score=[x.adj[1]-y.adj[1],x.short,x.sq,x.other,x.hints[1],-y.hints[1],x.i,y.i];
        if(!best||compare(score,best)<0){best=score;lo=x;hi=y;}
    }
    a(best);return [lo,hi];
}
function inspect(cat,flow,paths){
    a.equal(sha(ref),'3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3');
    a.equal(paths.length,1680);
    const rows=[],groups=[],arms={};
    const unique=(ls,k)=>new Set(ls.map(x=>x[k])).size;
    for(const r of [2,4]){
        const base=[];
        for(let i=0;i<96;i++){
            const q=cat[i],v=flow.trace[i];
            if(q.case[0]!==r)continue;
            const e=entry(q,v,baseline(...q.case),i);
            if(q.case.slice(2).join('/')==='32/3/-O1'&&v.shortest===8)base.push(e);
        }
        const sub=[];
        for(const route of representatives(r)){
            const i=rows.length,[q,x]=paths[i];
            a.deepEqual(q.case,[r,'path',32,3,'-O3']);
            const v=replay(q,x),e=entry(q,v,route,i);sub.push(e);rows.push(e);
        }
        a.equal(unique(sub,'src'),840);
        const histogram=f=>counts(sub.map(f));
        groups.push({rows:r,paths:sub.length,bins:unique(sub,'cubin'),bodies:unique(sub,'body'),
            registers:histogram(x=>x.regs),other:histogram(x=>x.other),short:histogram(x=>x.short),
            gaps:histogram(x=>x.gap),dev:histogram(x=>x.dev),adjA:histogram(x=>x.adj[0]),adjB:histogram(x=>x.adj[1]),
            hintsB:histogram(x=>x.hints[1]),rename:histogram(x=>x.renames)});
        const [lo,hi]=select(sub);
        a.equal(lo.regs,80);a.equal(hi.regs,80);
        const order=x=>[-x.adj[1],x.other,x.regs,x.i];
        const even=base.sort((x,y)=>compare(order(x),order(y)))[0];
        arms['m'+r+'l']={family:'path',query:lo};arms['m'+r+'h']={family:'path',query:hi};
        arms['m'+r+'e']={family:'base',query:even};
    }
    a.equal(unique(Object.values(arms).map(x=>x.query),'body'),6);
    const result={groups,arms,permutations_each:40320,label_factor:48,total:rows.length,
        distinct_loops:unique(rows,'body'),distinct_images:unique(rows,'cubin'),
        distinct_including_base:unique([...rows,...cat],'body'),
        sites:rows.reduce((s,e)=>s+256+e.other,0),matrix_sites:rows.length*256,
        chains:rows.length*8,device:false,catalog:flow.catalog,file:sha(read('paths82.json.gz'))};
    a.deepEqual(result,json('selection82.json'));
    return result;
}
function full(){
    const {cat,flow}=baseAudit();
    const z=inspect(cat,flow,json('paths82.json.gz'));
    console.log('Verified',z.total+cat.length,'builds,',z.sites+flow.slots,'loop positions,',
        z.chains+flow.chains,'chains and',Object.keys(z.arms).length,'selections');
}
if(require.main===module)full();
module.exports={baseAudit,replay,owners,representatives,source,select,inspect,entry,baseline};
