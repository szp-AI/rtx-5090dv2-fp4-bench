"""One decision across the R107 screens and R113. No GPU is opened."""
from pathlib import Path
from functools import lru_cache
from base64 import b64decode
import gzip,json,math,sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r114').is_dir() else HERE.parent/'release'
LOCKS={'r74':'9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2',
       'r107':'8b903a79e63ae64c95d1849681aa1c07bb023568d6088b9d3a936022c3b3ee55',
       'r113':'9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a',
       'r114':'13f9cefd7e71b4c51c81faa479d92ce2f7dd01aa6014eeccabaccd7edeea93e5'}
def pin(folder,ref):
    def read(name,wanted):
        p=folder/name
        if Path(name).name!=name or p.is_symlink():raise ValueError('path')
        buf=p.read_bytes()
        if hashlib.sha256(buf).hexdigest()!=wanted:raise ValueError('digest '+name)
        return buf
    for line in read('SHA256SUMS',ref).decode('ascii').splitlines():
        digest,k=line.split('  ');read(k,digest)
for key,h in LOCKS.items():pin(ROOT/key,h)
sys.path[:0]=[str(HERE),*(str(ROOT/k) for k in LOCKS)]
import fresh107 as f, route107 as r, audit107 as a
import plan113 as p, study113 as study, verify114 as checks
from fresh107 import need,sha,enc
from verify114 import t
def family():
    old=r.bounds()
    trials=old['contrasts']+p.schema()['rule']['contrasts']
    ceiling=120
    tail=sum(math.comb(144,j) for j in range(95,145))
    need(trials==114 and ceiling==p.schema()['rule']['threshold_family'] and 100*ceiling*tail<2**144,'contrasts')
    return dict(included=trials,reserved=ceiling,threshold=95,trials=144,
        union_numerator=str(ceiling*tail),denominator=str(2**144),requires_fair_independent_assignment=True)
@lru_cache(None)
def describe(label):
    need(label in p.FOLD,'promotable label')
    cfg=r.identity(106,'c31');n=p.FOLD[label];q=p.schema();k=q['keys'][label]
    need(cfg['module']==k and cfg['args']==q['args'][label] and len(cfg['args'])==31 and
         cfg['image']==q['arms'][k]['image'] and cfg['issued']==q['instructions'] and
         cfg['words']==q['words'] and cfg['ops']==q['ops'] and cfg['grid']==510 and cfg['threads']==128,'core')
    return dict(label=label,fold=n,bytes=t.size(n),copies=30*(2+n),plan=sha(enc(q)),fill=checks.TOKEN,
        layout=sha(enc([t.schedule(n,i) for i in range(30)])),consumer=checks.FROZEN)
def promote(result):
    need(result['continuous_verdict'] is None and result['independent_randomness_verified'] is False,'scope')
    s=result['results'];label=s['selected'];name=describe(label)
    need(s['candidates']==([label] if s['advance'] else []),'choice')
    if not s['advance']:return []
    need(s['advance'] is True and s['primary']['pass_gate'] is True and result['timing_usable'] is True
         and result['event_excess']==0,'vote')
    plain=s['plain'];times=[]
    for key in r.TIMES:
        cell=plain[key][label]
        need(cell['n']==48 and type(cell['ns']) is int and cell['ns']>0,'calibration')
        times.append(cell['ns'])
    core=r.identity(106,'c31')
    capacity=result['capacity_blocks'][core['module']]
    need(type(capacity) is int and 0<capacity*core['threads']<=1536 and
         capacity*core['threads']*core['reg']<=65536,'capacity')
    return [dict(executable=core,blocks=capacity,fixed_48_ns=times,screen=result['source_sha256'],
         rank=[max(times),times[0],31,113,label],prefix=name)]
def join(legacy,report):
    sources={} if legacy is None else legacy['sources'].copy()
    sources['113']=report['source_sha256']
    options=[] if legacy is None else [dict(v,prefix=None) for v in legacy['ranked']]
    options.extend(promote(report))
    options.sort(key=lambda x:x['rank'])
    return dict(sources=sources,bounds=family(),ranked=options,selected=options[0] if options else None)
def assess(files):
    need(type(files) is dict and files,'evidence')
    other={k:v for k,v in files.items() if k!=113}
    legacy,details=r.assess(other) if other else (None,{})
    if 113 not in files:
        options=[dict(v,prefix=None) for v in legacy['ranked']]
        return dict(sources=legacy['sources'],bounds=family(),ranked=options,selected=options[0] if options else None),details
    report=study.audit(files[113])
    if 106 in files:
        def proof(k):
            return b64decode(json.loads(gzip.decompress(files[k]))['validation'],validate=True)
        need(proof(106)==proof(113),'same R105 validation')
        need(report['capacity_blocks']==details['106']['capacity_blocks'],'same R105 capacity')
    details['113']=report
    return join(legacy,report),details
def cli(ap):
    r.cli(ap);ap.add_argument('--r113',type=Path)
def sources(args):
    data=r.sources(args)
    if args.r113:data[113]=args.r113.read_bytes()
    return data
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    cli(ap)
    data=sources(ap.parse_args())
    report=assess(data)[0] if data else dict(family=family(),variants=[describe(x) for x in p.NEW])
    print(enc(report).decode())
