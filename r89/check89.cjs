'use strict';
// Standard-library replay of time contrasts and packed numerical inputs.
const fs=require('node:fs'),path=require('node:path'),zip=require('node:zlib'),ok=require('node:assert/strict'),c=require('node:crypto');
const same=ok.deepEqual;
const read=n=>fs.readFileSync(path.resolve(__dirname,n)),sha=b=>c.createHash('sha256').update(b).digest('hex');
const pin=(n,h)=>{let b=read(n);same(sha(b),h);return b;};
const assign=(q,fn)=>Object.fromEntries(q.map(k=>[k,fn(k)]));
const total=x=>x.reduce((a,b)=>a+b,0);
const root=fs.existsSync(path.resolve(__dirname,'../r86'))?'../':'../release/';
const tags=['f4','f8','f2','f82','f42'];
const report=JSON.parse(read('analysis89.json'));
function compare(a,b){
   if(typeof a==='number'){
      ok(Number.isFinite(b)&&Math.abs(a-b)<=3e-13*Math.max(1,Math.abs(b)));return;
   }
   if(a===null||typeof a!=='object'){same(a,b);return;}
   same(Object.keys(a).sort(),Object.keys(b).sort());
   for(let k in a)compare(a[k],b[k]);
}
function sign(d){
   const wins=d.filter(x=>x>0).length,losses=d.filter(x=>x<0).length;
   const n=wins+losses;
   let count=0;
   for(let i=0;i<2**n;i++){
      let s=i.toString(2).split('1').length-1;
      if(Math.min(s,n-s)<=Math.min(wins,losses))count++;
   }
   return {wins,losses,raw_p:count/2**n};
}
function history(){
   const d=JSON.parse(pin('history89.json',report.prior));
   same(d.source,'2bede6a9fb6907dce28ef5f8b74fc3cf1e3d4ce4');
   const compared={},pairs={};
   const all=d.records;
   for(let [name,g] of Object.entries(all)){
      const long=name==='steady',ne=long?55:1;
      same(g.length,long?10:240);
      for(let j=0;j<g.length;j+=10){
         let h=g.slice(j,j+10),v=h.map(x=>x[2]);
         same(v.slice(0,5).sort(),tags.slice().sort());same([...v].reverse(),v);
         for(let [idx,n,t,m,w,e] of h){
            same(idx,long?12:Math.floor(j/20));same(n,h[0][1]);ok(tags.includes(t));
            ok([idx,n,m,w,e].every(Number.isSafeInteger));ok(0<e&&e<w);
            if(long){same([n,m],[16384,12]);ok(w>=1e10);}
            else {same(n*m,131072);ok([16384,32768].includes(n));}
         }
      }
      compared[name]=assign(tags,tag=>{
         let x=g.filter(r=>r[2]===tag);
         const each=BigInt(x[0][1])*BigInt(x[0][3])*BigInt(ne)*2139095040n;
         const wall=x.map(r=>r[4]),ns=total(wall),event_ns=total(x.map(r=>r[5]));
         let work=each*BigInt(x.length);
         return {ns,event_ns,windows:x.length,work:work.toString(),wall_TOPS:Number(work)/ns/1000,
             event_TOPS:Number(work)/event_ns/1000,peak_TOPS:Number(each)/Math.min(...wall)/1000};
      });
   }
   for(let i=0;i<12;i++)same(new Set(all.formats.slice(20*i,20*i+20).map(x=>x[1])).size,2);
   const reduce=(tag,idx)=>Array.from({length:12},(_,i)=>total(all.formats.filter(x=>x[2]===tag&&x[0]===i).map(x=>x[idx])));
   const span=x=>[Math.min(...x),Math.max(...x)];
   for(let [k,col] of [['wall',4],['event',5]]){
      for(let [i,a] of tags.entries())for(let b of tags.slice(i+1)){
         let x=reduce(a,col),y=reduce(b,col),v=pairs[a+'_'+b]??={};
         let buckets=[];
         for(let mask=0;mask<4096;mask++){
            if(mask.toString(2).split('1').length>3)continue;
            let keep=(_,j)=>!(mask&(1<<j));
            buckets.push(total(y.filter(keep))/total(x.filter(keep)));
         }
         same(buckets.length,79);
         v[k]={...sign(x.map((t,j)=>y[j]-t)),input_span:span(y.map((v,j)=>v/x[j])),pooled_span:span(buckets)};
      }
      let floor=0;
      Object.values(pairs).map(r=>r[k]).sort((a,b)=>a.raw_p-b.raw_p).forEach((x,i)=>{
         x.holm=floor=Math.min(1,Math.max(floor,(10-i)*x.raw_p));
      });
   }
   const ns=Object.values(compared.steady).map(r=>r.ns);
   const out={compared,pairs,omit_per_pair:79,spread:Math.max(...ns)/Math.min(...ns)-1,long_inputs:1,short_inputs:12,independent_measurement:false};
   compare(out,report.history);
   return out;
}
function compiler(){
   const data=zip.gunzipSync(read('catalog89.json.gz'));
   const q=JSON.parse(data),s=report.programs;
   same(sha(data),s.catalog);same(q.length,84);
   const base=read(root+'r61/q0.cu').toString('ascii');
   const change=(label,u)=>{
      let code=base.replace('#pragma unroll 16','#pragma unroll '+u);
      if(label==='mx2')code=code.replace('::mxf4nvf4.', '::mxf4.');
      if(label.endsWith('2'))code=code.replace('scale_vec::4X','scale_vec::2X');
      if(label==='nv4')code=code.replace('f32.ue8m0','f32.ue4m3');
      return sha(code);
   };
   let chains=0,renamed=0;
   for(let i=0;i<q.length;i+=4){
      const w=q.slice(i,i+4),u=1<<((i/4)%7),opt=1+Math.floor(i/28);
      same(w.map(x=>x.label),['base','mx2','nv2','nv4']);
      same(w.map(x=>x.scale),['E8.4X','E8','E8','UE4M3.4X']);
      for(let k of ['loops','chains','locations','non_matrix','normalized','slots','reg'])
          for(let r of w)same(r[k],w[0][k]);
      for(let k of ['section','body','cubin_sha256']){
         same(w[1][k],w[2][k]);same(new Set(w.map(x=>x[k])).size,3);
      }
      same(new Set(w.map(x=>x.ptx_sha256)).size,4);
      for(let [j,r] of w.entries()){
         same([r.unroll,r.opt,r.reg,r.stack,r.loads,r.stores,r.local],[u,'-O'+opt,opt===1?112:134,0,0,0,0]);
         same(r.unit_sha256,change(r.label,u));same(r.differences,j?r.sites:0);
         same(r.loops.map(x=>x.mma),u>2?[16*u,16]:[16*u]);same(r.sites,total(r.loops.map(x=>x.mma)));
         same(r.chains.length,r.loops.length);
         if(opt===3)same(q[i+j-28].section,r.section);
         for(let [l,d] of r.chains.entries()){
            const g=r.loops[l];
            same(d.updates*16,g.mma);same([d.fragments,d.scalar_chains],[16,64]);
            same(total(d.distances.map(x=>x[1])),g.mma);
            same(total(d.distances.map(x=>x[0]*x[1])),16*g.mma);
            same(g.count,(g.end-g.start)/16+1);same(g.count,g.mma+g.pads+g.other);same(total(g.updates),g.mma);
            chains+=d.fragments;renamed+=d.renamed;
         }
      }
   }
   const variants=assign(['unit_sha256','ptx_sha256','body','section','cubin_sha256','normalized'],k=>new Set(q.map(t=>t[k])).size);
   const sum=k=>total(q.map(x=>x[k]));
   same(s,{catalog:sha(data),variants,groups:21,programs:84,renamed,chains,slots:sum('slots'),sites:sum('sites'),changed:sum('differences'),reference_indices:[72,73,75]});
   same(q[72].cubin_sha256,'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30');
   return s;
}
function packed(buf,q){
   const R=510*8192*3,D=510*36;
   same(buf.length,R+2*D);
   const x=buf.subarray(0,R),a=buf.subarray(R,R+D),b=buf.subarray(R+D);
   same([sha(x),sha(a),sha(b)],[q.panel,q.meta,q.converted]);
   const bins=[0,0],scale=[],masks=[];
   for(let k=0;k<510;k++){
      const p=36*k;
      ok(a.subarray(p,p+32).equals(b.subarray(p,p+32)));
      for(let v=0;v<8;v++){
         let t=a.readUInt32LE(p+v*4),i=[4,8,12,9,13,14].indexOf(t&15);
         ok(i>=0&&t===(t&15)*0x11111111);masks.push(i);
      }
      for(let j=0;j<4;j++){
         const s=a[p+32+j],z=b[p+32+j];
         ok([126,127].includes(s)&&[48,56].includes(z));
         same(2**(s-127),(1+(z%8)/8)*2**((z>>3)-7));same(s,a[p+32]);
      }
      bins[a[p+32]-126]++;scale.push(2**(b[p+32]/8-7));
   }
   same(q.counts,bins);same(sha(masks.join('')),q.masks);
   const {scatter}=require(root+'r86/layout86.cjs');
   let lut=[0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12];
   const [A,B]=[0,1].map(side=>{
      let codes=scatter(x,a,0,side).out;
      let vals=new Int8Array(codes.length);
      for(let j=0;j<vals.length;j++)vals[j]=lut[codes[j]];
      return vals;
   });
   const part=new Float32Array(q.words),out=new Float32Array(q.words);
   for(let chunk=0;chunk<4;chunk++){
      let n=0;
      for(let tile=0;tile<510;tile++){
         let factor=q.rounds*scale[tile]**2/2;
         for(let r=0;r<128;r++){
            let ap=(tile*128+r)*128+32*chunk;
            for(let col=0;col<64;col++){
               let bp=(tile*64+col)*128+32*chunk,dot=0;
               for(let j=0;j<32;j++)dot+=A[ap+j]*B[bp+j];
               part[n]=dot;out[n]+=dot*factor;n++;
            }
         }
      }
      same(n,q.words);same(sha(Buffer.from(part.buffer)),q.partial[chunk]);
   }
   same(sha(Buffer.from(out.buffer)),q.out);
   return q.words;
}
function numeric(dir){
   const meta=report.numeric,forms=JSON.parse(pin('formats89.json',meta.source)),
         data=JSON.parse(pin('inputs89.json',forms.inputs));
   same(data.samples.length,9);same(forms.cases.length,9);
   let words=0,scales=[0,0],checked=0;
   for(let [i,q] of forms.cases.entries()){
      const u=data.samples[i];
      same([q.index,q.rounds,q.out,q.panel,q.meta,q.words],[i,u.rounds,u.output_sha256,...u.input_sha256,u.words]);
      same(q.rounds,i?32768:1);same(q.words,4177920);same(q.grouped,1044480);
      same(total(q.counts),510);words+=q.words;
      scales=scales.map((k,j)=>k+q.counts[j]);
      if(dir)checked+=packed(fs.readFileSync(path.join(dir,'wire0'+i+'.bin')),q);
   }
   same([words,scales,words*3],[meta.logical_words,meta.scales,meta.representation_checks]);
   same(checked,dir?words:0);
   return checked;
}
function run(){
   for(let [k,v] of Object.entries(report.sources))pin(k,v);
   same([report.new_device_test,report.duration_result],[false,null]);
   let q=compiler(),r=history(),n=numeric(process.argv[2]);
   console.log('Rechecked',q.programs,'compilations',q.sites,'sites',Object.keys(r.pairs).length,'historical pairs',n,'direct outputs');
}
if(require.main===module)run();
module.exports={history,numeric,compiler,packed,sign};
