'use strict';
const path=require('node:path'),fs=require('node:fs'),ok=require('node:assert/strict');
const hash=b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const read=f=>fs.readFileSync(path.resolve(__dirname,f));
const root=fs.existsSync(path.resolve(__dirname,'../r86'))?'../r86/':'../release/r86/';
const seal=read(root+'SHA256SUMS');
ok.equal(hash(seal),'db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0');
for(const row of seal.toString().trimEnd().split('\n')){
  const [h,name]=row.split('  ');ok.equal(name,path.basename(name));ok.equal(hash(read(root+name)),h);
}
const {shape,metadata,dots}=require(root+'layout86.cjs');
const files=read('inputs95.json');
ok.equal(hash(files),'e182b3f153606ab0a65682d8414872c8ba54df473e2b7e9212cb826658565c42');
const q=JSON.parse(files);
const old=JSON.parse(read(root+'inputs86.json'));
function test(folder){
  let words=0,scalar=0;
  ok.deepEqual(Object.keys(q).sort(),['cases','data']);
  const seeds=new Set(old.seeds),outputs=new Set(old.samples.map(x=>x.output_sha256)),inputs=new Set(old.samples.map(x=>x.input_sha256.join('.')));
  for(const stage of ['test']){
    const {data,cases}=q;
    ok.equal(data.device_run,false);ok.deepEqual(data.ownership,old.ownership);
    ok.equal(data.seeds.length,9);ok.equal(cases.length,9);
    for(let j=0;j<9;j++){
      const d=data.samples[j],x=cases[j];
      ok.equal(d.errors,0);ok.equal(x.words,4177920);ok.equal(x.out,d.output_sha256);
      ok.equal(x.rounds,j?32768:1);ok.equal(d.rounds,x.rounds);
      const s=BigInt(data.seeds[j]);ok(s>=1n<<63n&&s<1n<<64n);
      seeds.add(s.toString());outputs.add(x.out);inputs.add(d.input_sha256.join('.'));
      ok.deepEqual(Object.keys(x.mapped).sort(),['a60','a61','a64','a69']);
      for(const value of Object.values(x.mapped))ok.equal(value,x.out);
      words+=x.words;
      if(folder){
        const wire=fs.readFileSync(path.resolve(folder,stage+j+'.bin')),n=12533760;
        ok.equal(wire.length,n+18360);
        const desc=wire.subarray(n);
        ok.equal(hash(wire.subarray(0,n)),d.input_sha256[0]);
        ok.equal(hash(desc),d.input_sha256[1]);
        let masks='',scales='';
        for(let k=0;k<510;k++){
          for(let u=0;u<8;u++){
            const i=[4,8,12,9,13,14].indexOf(desc[36*k+4*u]&15);
            ok(i>=0);masks+=i;
          }
          scales+=desc[36*k+32]-126;
        }
        const record={...x,masks,scales};
        ok.equal(hash(masks+scales),x.profile);
        ok(metadata(record,d,j).equals(desc));
        scalar+=dots(shape(wire,desc,0,x.a),shape(wire,desc,1,x.b),record);
      }
    }
    console.log('Holdout',stage,words,scalar);
  }
  ok.equal(words,37601280);ok.equal(scalar,folder?words:0);
  ok.equal(seeds.size,18);ok.equal(outputs.size,18);ok.equal(inputs.size,18);
}
if(require.main===module){ok(process.argv.length<=3);test(process.argv[2])}
module.exports={test};
