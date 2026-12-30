'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict'),eq=ok.deepStrictEqual;
const {sha,file,encode,hist,readset,reverse,seq,add}=require('./flow99.cjs');
const W=4177920,steps=65536,parts=[1,2,4,8,16,32];
const source=fs.existsSync(path.join(__dirname,'../r95'))?'../':'../release/';
const neighbor=k=>JSON.parse(fs.readFileSync(path.join(__dirname,source,k)));
function markers(){
 const book=file('labels99');
 const x=Buffer.alloc(12533760),d=Buffer.alloc(18360);
 for(let p=0;p<510;p++){
    x.fill(17,p*24576,p*24576+8192);
    for(let j=0;j<8;j++)d.fill(17*[4,8,12,9,13,14][(p+j)%6],36*p+4*j,36*p+4*j+4);
    d.fill(125,36*p+32,36*p+36);
 }
 eq(book.inputs,[sha(x),sha(d)]);eq(book.device,false);eq(book.score_credit,0);
 eq(book.rows.length,6);
 const counts=[];
 for(let [i,s] of parts.entries()){
    const entry=book.rows[i],k=s===32?3:2;
    let ordinary=[],labeled=[];
    const ids=seq(k).map(j=>j+32768),ys=[],digests=[];
    for(let j of seq(k)){
       const acc=seq(s).map(b=>j===0?0:j===1?(b<16?2**b:0):(b>=16?2**(b-15):0));
       for(let b=0;b<s;b++){
          const step=steps/s;
          // Verify each unit dot as 64 increments of 1/64 in worst case.
          for(let u=0;u<step;u++)acc[b]=Math.fround(acc[b]+1);
          ok(acc[b]*64<2**24);
       }
       let v=acc.slice();
       while(v.length>1)v=seq(v.length/2).map(b=>Math.fround(v[2*b]+v[2*b+1]));
       const gold=v[0];ys.push(gold);
       if(j===0)ordinary=acc;else labeled.push(acc);
       const buf=Buffer.alloc(4);buf.writeFloatLE(gold,0);digests.push(sha(Buffer.alloc(W*4,buf)));
    }
    eq(new Set(ys).size,k);
    let wrong=0;
    for(let a of seq(s))for(let b of seq(s))if(a!==b){
       eq(ordinary[a],ordinary[b]);
       ok(labeled.some(v=>v[a]!==v[b]));wrong++;
    }
    // Each marked leaf contributes exactly one bit. Addition can only
    // decrease total popcount. A fixed-length passing sum allows no carry.
    const bitcount=n=>n.toString(2).split('1').length-1;
    eq(add(ys.map(t=>bitcount(t-steps))),s);
    const labels=seq(s).map(i=>labeled.map(y=>y[i]-steps/s));
    eq(new Set(labels.map(x=>x.join(','))).size,s);
    ok(labels.every(row=>add(row.map(bitcount))===1));
    let ways=1n;
    for(let i=1n;i<=BigInt(s);i++)ways=ways*(BigInt(s)-1n+i)/i;
    eq(entry,{parts:s,params:ids,targets:ys,output_digests:digests,duplicates:wrong,unchanged_ordinary:wrong,
       missed_tagged:0,passing_multisets:1,same_length_multisets:String(ways)});
    counts.push(...digests);
 }
 const numeric=file('numeric99');
 eq(numeric.marked,counts);eq(numeric.cross,neighbor('r97/witness97.json').cases.flatMap(x=>x.hashes.slice(2)));
 eq(numeric.ordinary.map(x=>x.output),neighbor('r95/inputs95.json').data.samples.map(x=>x.output_sha256));
 ok(numeric.ordinary.every(x=>x.words===W&&x.max_units>0&&x.max_units<2**24));
 eq([numeric.device,numeric.credited,numeric.word_comparisons],[false,0,259*W]);
 return book;
}
const shapes=[[1,1],[1,2],[2,1],[2,2],[1,4],[4,1],[2,4],[4,2],[4,4]];
function selection(){
 const rec=file('selection99'),labels=markers(),all=[];
 for(let [r,c] of shapes){
    for(let count of [4,8,16,32])if(r*c<=count){
       const s=count/(r*c);
       for(let ord of (s===1||r*c===1?['linear']:['linear','group'])){
          for(let length of [64,128,256])for(let opt of ['-O1','-O3'])all.push([r,c,s,ord,length,opt]);
       }
    }
 }
 const owners=shapes.map(([r,c])=>{
    const b=Buffer.alloc(4*8192);
    for(let row=0;row<128;row++)for(let col=0;col<64;col++){
       const y=row>>4,x=col>>3;
       const warp=Math.floor(y/r)*(8/c)+Math.floor(x/c);
       const l=4*(row%8)+(col>>1)%4,j=y%r*c+x%c,h=2*((row>>3)%2)+col%2;
       b.set([warp,l,j,h],4*(row*64+col));
    }
    return {shape:[r,c],digest:sha(b)};
 });
 eq(rec.mapping,owners);
 let sets=[];
 for(let key of ['base','tagged']){
    const [d,a]=readset(key),v=rec[key],regs=d.map(x=>x.registers);
    eq(d.map(x=>x.case),all);eq(d.length,324);eq(a.length,324);
    const results=d.map((r,i)=>reverse(r,a[i]));
    sets.push([d,a,results]);
    let totals={};
    for(let name of ['chains','merged','loop_mma','loop_other','moves','renamed'])totals[name]=add(results.map(x=>x[name]));
    const one=results.filter(x=>x.short===x.fragments).length,two=results.filter(x=>x.short===2*x.fragments).length;
    eq(one+two,324);if(key==='tagged')eq(two,324);
    eq(v,{count:324,images:new Set(d.map(x=>x.cubin_sha256)).size,programs:new Set(d.map(x=>x.unit_sha256)).size,
       register_range:[Math.min(...regs),Math.max(...regs)],loop_rows:add(a.map(x=>x[0].length)),exit_rows:add(a.map(x=>x[1].length)),
       short_one:one,short_two:two,split:results.filter(x=>x.parts>1).length,totals,spill_bytes:0,all_features:sha(encode(results))});
 }
 const [[d0,a0],[d,a,v]]=sets;
 eq(rec.register_delta,hist(d.map((x,i)=>x.registers-d0[i].registers)));
 eq([rec.same_body,rec.same_exit],[0,1].map(k=>a.filter((x,i)=>encode(x[k])===encode(a0[i][k])).length));
 const candidates={s04:3,s08:9,s16:15,s32:21,alt8:51,grp8:57};
 eq(Object.keys(rec.chosen).sort(),Object.keys(candidates).sort());
 for(let [name,i] of Object.entries(candidates)){
    const [r,c,s,t,len,opt]=all[i],grid=4080/(r*c);
    eq([r,c,s,t,len,opt],[1,name.startsWith('s')?1:2,name.startsWith('s')?Number(name.slice(1)):8,name==='grp8'?'group':'linear',128,'-O3']);
    eq(v[i].shortest,r*c*s);eq(v[i].longest,v[i].shortest);eq(v[i].loop_other,5);eq(v[i].renamed,0);
    eq(rec.chosen[name],{index:i,case:all[i],digest:d[i].cubin_sha256,registers:d[i].registers,flow:v[i],grid,threads:256,
        checks:labels.rows.find(x=>x.parts===s).params,per_job_adds:W*(s-1),operand_groups:grid*8*(r+c),independent_outputs:W});
 }
 eq([v[51].both,v[57].both],[0,112]);
 eq([rec.mma,rec.credit_per_job,rec.words,rec.measured_TOPS,rec.device],[2139095040,70093866270720,W,null,false]);
 console.log('R99 reverse flow',d.length+d0.length,'candidates',Object.keys(rec.chosen).length,'ordinary and labeled CPU checks',259*W);
}
if(require.main===module)selection();
module.exports={markers,selection};
