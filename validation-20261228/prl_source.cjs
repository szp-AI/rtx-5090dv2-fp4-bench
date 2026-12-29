'use strict';
// Validate the raw, private sensor time origin and session counter evidence.
const assert=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs'),z=require('node:zlib');
const token='7f96227d9cf98be616329cccef5378c3dbaa399feb22d7238a3a6dae7597849f';
const primary=563925,extra=566280,D=86400,work=1n<<53n;
const plan={id:token,fixed:primary,additional:extra,width:D};
const src=f=>JSON.parse((f.endsWith('.gz')?z.gunzipSync(fs.readFileSync(f)):fs.readFileSync(f)).toString('utf8'),
  (k,v,ctx)=>{
    if(k==='unit')assert.equal(ctx.source,work.toString());
    else if(typeof v==='number')assert(Number.isSafeInteger(v));
    return v
  });
const hash=v=>crypto.createHash('sha256').update(v).digest('hex');
const canon=v=>JSON.stringify(v,(_,x)=>x&&typeof x==='object'&&!Array.isArray(x)?
    Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
const num=x=>Number.isSafeInteger(x)&&x>=0;
function checked(d,epoch,synthetic=false){
    assert.equal(d.schema,'peakminer-numeric-1');assert.equal(d.unit,Number(work));
    const a=d.binding;
    assert(a&&num(a.epoch)&&a.epoch>0&&typeof a.salt==='string'&&/^[a-f0-9]{64}$/.test(a.salt));
    assert.equal(BigInt(a.epoch),BigInt(epoch));
    const id=hash(Buffer.concat([Buffer.from('prl-epoch-v1\0'),Buffer.from(a.salt,'hex'),
         Buffer.from('|'+a.epoch+'|563925|566280|86400')]));
    assert.equal(id,a.plan);assert.equal(id===token,!synthetic);
    assert.equal(hash(canon([d.schema,d.unit,d.parts,a.epoch,a.salt])),a.source_hash);
    let tail=[],included=[],all=[],end=0;
    assert(d.parts.length>0&&d.parts[0].first===0);
    for(const p of d.parts){
        assert(num(p.first)&&num(p.last)&&end<=p.first&&p.first<=p.last);
        end=p.last;
        assert(p.jobs.length&&(!p.outcomes.length||p.reports.length));
        assert.equal(!!p.version,!!p.reports.length);
        for(const row of [p.jobs,p.outcomes.map(k=>k[0]),p.reports.map(k=>k[0])]){
            let last=p.first;
            for(let t of row){assert(num(t)&&last<=t&&t<=end);last=t}
        }
        const yes=[],bad=[],stream=[];
        for(const [t,k,lat] of p.outcomes){
            if(k==='ok'||k==='invalid')stream.push(k);
            if(k==='ok'){assert(t>=p.jobs[0]&&num(lat));yes.push(t)}
            else if(k==='invalid')bad.push(t);
            else assert(['closed','error','stale'].includes(k))
        }
        let lastTime=null,n=0,m=0,seen=0,accepted=0;
        for(const report of p.reports){
            const [t,h,u,v]=report;
            assert(report.length===10&&(h===null||(num(h)&&h<50000)));
            if(lastTime!==null)assert(lastTime<t&&t-lastTime<=70);
            lastTime=t;
            assert(num(u)&&num(v)&&u>=n&&v>=m);
            for(const [idx,ts] of [[u,yes],[v,bad]]){
                assert(idx<=ts.length&&(idx===0||ts[idx-1]<=t)&&(idx===ts.length||ts[idx]>=t))
            }
            while(seen<u+v)if(stream[seen++]==='ok')accepted++;
            assert.equal(accepted,u,'counters must describe one prefix');
            n=u;m=v;
        }
        for(let k=0;k<yes.length;k++){all.push(yes[k]);(k<n?included:tail).push(yes[k])}
    }
    return {yes:all,tail,included,plan:{...plan,id},hash:a.source_hash};
}
module.exports={checked,src,plan};

