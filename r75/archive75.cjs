'use strict';
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto'),z=require('node:zlib'),ok=require('node:assert/strict');
const read=k=>fs.readFileSync(path.resolve(__dirname,k));
const sha=v=>crypto.createHash('sha256').update(v).digest('hex');
function run(){
 const meta=JSON.parse(read('catalog75.json')),size=114688,chunks=[];
 ok(meta.size>0&&meta.size<40*2**20&&meta.parts.length===Math.ceil(meta.size/size));
 for(let [i,t] of meta.parts.entries()){
    ok.equal(t.name,'part'+String(i).padStart(3,'0')+'.json.gz');
    const b=read(t.name);ok.equal(sha(b),t.stored);ok(b.length<2*size);
    const row=JSON.parse(z.gunzipSync(b,{maxOutputLength:2*size})),raw=Buffer.from(row.b,'base64');
    ok.deepEqual(row,{b:raw.toString('base64'),i,left:i*size});
    ok.equal(raw.length,Math.min(meta.size-i*size,size));ok.equal(raw.length,t.size);
    ok.equal(sha(raw),t.sha);chunks.push(raw);
 }
 const buf=Buffer.concat(chunks);ok.equal(buf.length,meta.size);ok.equal(sha(buf),meta.sha);
 const decoded=z.gunzipSync(buf,{maxOutputLength:75*2**20});ok.equal(sha(decoded),meta.logical);
 const d=JSON.parse(decoded),fixed=new Set(['layout','warm','measure','q0','aa','p2','d2','t2','t4','s2','s4','b2','b4','u2','u4']);
 for(let r of d.rows)if(['b2','b4','t2','t4'].includes(r.tag))delete r.markers.data;
 function inspect(x){
    if(x===null||typeof x==='boolean')return;
    if(typeof x==='number'){ok(Number.isFinite(x)&&Math.abs(x)<2**53);return}
    if(typeof x==='string'){ok(fixed.has(x)||/^[a-f0-9]{64}$/.test(x));return}
    if(Array.isArray(x)){x.forEach(inspect);return}
    for(let [k,v] of Object.entries(x)){ok(/^[A-Za-z0-9._]+$/.test(k));inspect(v)}
 }
 inspect(d);return buf;
}
module.exports={run};
