// Independent file-level reconstruction, with no Python, compiler or device.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const base=path.resolve(__dirname,'..'),read=k=>fs.readFileSync(path.join(base,k));
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
const name='k780_pm_bounded.py',src=process.argv[2]?fs.readFileSync(process.argv[2]):read('../'+name);
const lf=Buffer.from(src.toString('latin1').replaceAll('\r\n','\n'),'latin1');
const crlf=Buffer.from(lf.toString('latin1').replaceAll('\n','\r\n'),'latin1');
assert(src.equals(lf)||src.equals(crlf));
assert.equal(lf.length,18712);assert.equal(crlf.length,19158);
assert.equal(sha(lf),'d8bec627d1a8b796e13dce4bda5fe8e45094c4005df1f56372c2ee5550f2b52e');
const files=new Map();
function put(k,v){assert(!files.has(k));assert.match(v,/^[a-f0-9]{64}$/);files.set(k,v)}
put(name,sha(crlf));
for(const k of ['r38/SHA256SUMS','r47/plan.py','r55/joint.py','r56/acquire.py','r56/protocol.json'])put(k,sha(read(k)));
assert.equal(files.get('r56/acquire.py'),'143e8eb4814cea03220d19d916c522dce51e57945a8229cc8fb053d879894273');
assert.equal(JSON.parse(read('r56/protocol.json')).acquire_sha256,files.get('r56/acquire.py'));
assert(read('r56/acquire.py').includes("pinned(pmfile,'"+sha(crlf)+"')"));
for(const line of read('r38/SHA256SUMS').toString('ascii').trimEnd().split('\n')){
  const [h,k]=line.split('  ');
  if(!/^DV2-(P0|Next|Frontier|Run)\/[\w-]+\.(cu|py|json)$/.test(k))continue;
  assert.equal(sha(read('r38/'+k)),h);put('r38/'+k,h)
}
assert.equal(files.size,38);
const pair=JSON.parse(read('r38/DV2-P0/pair_refs.json'));
put('r38/DV2-P0/all_words.cubin',pair.checker);
for(const g of Object.values(pair.images))for(const [k,h] of Object.entries(g))put('r38/DV2-Next/bin/'+k+'.cubin',h);
for(const [k,v] of Object.entries(JSON.parse(read('r38/DV2-Frontier/images.json')).records))put('r38/DV2-Frontier/'+k+'.cubin',v.cubin_sha256);
assert.equal(files.size,55);
const list=sha([...files.keys()].sort().map(k=>files.get(k)+'  '+k+'\n').join(''));
const expected=[lf,crlf].map(x=>({source:sha(x),helper:sha(crlf),files:55,list_sha256:list,
  check:{compiled:17,device_run:false,elapsed_measurement:false,host_configs:['T 2424','R 2472','M 2472','B 2472','X 2472','S 2472','D 2472'].map(y=>'HOST '+y),
         input_bytes_same:true,source_files:38}}));
assert.deepEqual(JSON.parse(read('r59/preflight.json')),expected);
console.log('R59 expected 55-file digest verified. Host results are recorded observations.');
