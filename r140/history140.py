"""Read the original public histories. Reconstruct poll placement without relying on an exported gap."""
from pathlib import Path
import base64,sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import base140 as u,clock137
from base140 import HERE,ROOT,need,sha,enc,energy,review
def captures():
    for n,lock in clock137.LOCKS.items():
        folder=ROOT/('r'+n)
        manifest=(folder/'SHA256SUMS').read_bytes()
        need(sha(manifest)==lock,'original file list')
        docs={}
        for line in manifest.decode('ascii').splitlines():
            if not line.endswith('.json.gz'):continue
            h,f=line.split('  ')
            need(Path(f).name==f and not (folder/f).is_symlink(),'receipt')
            buf=(folder/f).read_bytes()
            need(sha(buf)==h,'original data')
            docs[f]=json.loads(gzip.decompress(buf))
        if n=='74':
            for mode in ('pilot','duration'):
                buf=bytearray()
                for i,name in enumerate(sorted(x for x in docs if x.startswith(mode))):
                    p=docs[name]
                    need(p['mode']==mode and p['offset']==len(buf) and p['sequence']==i,'part')
                    buf.extend(base64.b64decode(p['bytes'],validate=True))
                d=json.loads(gzip.decompress(buf))
                need(d['mode']==mode,'mode')
                yield 74,mode,d
        else:
            for f,d in sorted(docs.items()):yield int(n),f,d
def places(n,d):
    if n not in (70,73,74):
        rows=d['rows']
        yield from [(True,0,rows[0]['include_start'])]*13
        for r in rows:
            yield False,r['include_start'],r['begin_ns']
            yield False,r['end_ns'],r['checked_ns']
        finish=rows[-1]['checked_ns']
    else:
        parts=[d['segment']] if n==74 else d['segments']
        yield from [(True,0,parts[0]['start_ns'])]*12
        finish=0
        for part in parts:
            yield True,finish,part['start_ns']
            a=part['boot_ns']
            for j,r in enumerate(part['rows']):
                if n==74 and j%16==0:a=part['decisions'][j//16]
                bound=min(r[0],part['rows'][j-3][5]) if j>=3 else r[0]
                yield False,a,bound
                a=r[3]
            finish=part['end_ns']
            yield True,part['close_ns'],finish
    yield from [(True,finish,d['end_ns'])]*2
def audit(n,f,d):
    need(d['complete'] is d['seen'] is d['after_release'] is d['final_check'] is True,'incomplete')
    ss=d['samples'];cp=d['checkpoints']
    need(len(ss)>=15 and ss[0]['delta_mJ']==0 and 0<ss[0]['start_ns'] and ss[-1]['sample_ns']<d['end_ns'],'coverage')
    need(ss[11]['start_ns']>=11900000000,'idle start')
    for j,q in enumerate(ss):
        review.verify_sample(q)
        if j<12:
            need(q['C']<60 and q['W']<170 and q['util']<25,'idle')
            if j:need(q['start_ns']>=990000000+ss[j-1]['sample_ns'],'idle spacing')
        if j>=4:need(min(s['external'] for s in ss[j-4:j+1])<15,'external')
    prev=last=cursor=0
    for (force,lo,hi),(a,idx) in zip(places(n,d),cp,strict=True):
        need(max(prev,lo)<=a<=hi,'poll window')
        due=force or a-last>=205000000
        need(idx==(cursor if due else -1),'poll decision')
        if due:
            z=ss[cursor];cursor+=1
            need(z['start_ns']==a and a<=z['sample_ns']<=hi,'readout placement')
            last=a;prev=z['sample_ns']
        else:prev=a
    need(cursor==len(ss),'observations')
    energy.validate(ss)
    power=review.retries(ss,d['rechecks'])
    need(all(energy.milli(z['W'])>0 for z in power),'positive power')
    span=ss[12:-1]
    gaps=[q['e1_ns']-p['e0_ns'] for p,q in zip(span,span[1:])]
    if n in (70,73):
        a=d['segments'][4]['start_ns'];b=d['segments'][-1]['end_ns']
    elif n==74:a=d['segment']['start_ns'];b=d['segment']['end_ns']
    else:a=d['rows'][0]['include_start'];b=d['rows'][-1]['checked_ns']
    report=energy.compare(ss,a,b)
    inside=[r for r in ss if a<=r['start_ns'] and r['sample_ns']<=b]
    return dict(source=n,file=f,checkpoints=len(cp),polls=cursor,retries=len(d['rechecks']),
        idle12_ns=ss[11]['start_ns'],active_max_gap_ns=max(gaps),active_peak_index=12+gaps.index(max(gaps)),
        gaps_over_s=sum(v>10**9 for v in gaps),within=len(inside),peak_C=max(z['C'] for z in power),
        max_mW=max(energy.milli(z['W']) for z in power),window_ns=b-a,energy=report)
def history():
    rows=[audit(n,f,d) for n,f,d in captures()]
    need(len(rows)==16,'expected scope')
    return dict(scope='historical poll positions',pins=clock137.LOCKS,rows=rows)
if __name__=='__main__':
    need(sys.argv[1:] in (['--save'],['--verify']),'action')
    data=history()
    path=HERE/'history140.json'
    raw=enc(data)+b'\n'
    if sys.argv[1]=='--save':
        with path.open('xb') as f:f.write(raw)
    need(path.read_bytes()==raw,'saved result')
    print('Historical placements',sha(raw),len(data['rows']),sum(r['checkpoints'] for r in data['rows']))
