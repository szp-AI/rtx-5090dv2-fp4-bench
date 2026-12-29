"""Reproduce R63 exactly, then describe screening, readback and same-input subsets.
Additional subset comparisons never override the predeclared decision.
"""
from pathlib import Path
from fractions import Fraction
import hashlib,json,sys,gzip
here=Path(__file__).resolve().parent
core=(here.parent if (here.parent/'r63').is_dir() else here.parent/'release')/'r63'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
manifest=(core/'SHA256SUMS').read_bytes()
need(sha(manifest)=='31f3e01622183d4ce6a7de967240aba4ffd37173a2974691ec749d5d946da01f','protocol')
for row in manifest.decode('ascii').splitlines():
    h,f=row.split('  ')
    need(f==Path(f).name and sha((core/f).read_bytes())==h,'source')
sys.path.insert(0,str(core))
import trial24,audit24
def replay(doc):
    q=trial24.frozen()
    audit=audit24.replay(q,doc)
    for tag,blocks in doc['device_capacity'].items():
        label=q['arms'][tag]
        need(blocks*label['reg']*label['nt']<=65536,'register budget')
    pick=doc['pick']
    results={}
    for name in ['wall_ns','event_ns']:
        screen=[r for r in doc['rows'] if r['phase']=='screen']
        scored=[r for r in doc['rows'] if r['phase']=='holdout']
        def reduce(block,tag):
            sub=[r for r in block if r['tag']==tag]
            n=4*len(sub)
            need(n and all(t['count']==4 for t in sub),'batch size')
            full=sum(t['checked_ns']-t['include_start'] for t in sub)
            work=trial24.protocol.OPS*n
            return dict(launches=n,ns=sum(t[name] for t in sub),with_checks_ns=full,
                    tops=float(trial24.protocol.speed(sub,name)),
                    including_checks=float(Fraction(work,1000*full)))
        table={k:reduce(screen,k) for k in q['arms']}
        total={k:reduce(scored,k) for k in ('q0',pick)}
        groups=[]
        for index in range(3,11):
            part=[x for x in scored if x['index']==index]
            a,b=reduce(part,pick),reduce(part,'q0')
            need(a['launches']==b['launches']==32,'matched inputs')
            ratio=Fraction(b['ns'],a['ns'])
            groups.append(dict(index=index,wins=ratio>1,gain=ratio>Fraction(25561,25000),ratio=float(ratio)))
        need(total[pick]['tops']==audit['aggregate'][name]['candidate'] and
             total['q0']['tops']==audit['aggregate'][name]['baseline'],'replay')
        results[name]=dict(screen=table,totals=total,by_input=groups)
    audit['comparisons']=results
    return audit
def main():
    path=Path(sys.argv[1]) if len(sys.argv)>1 else here/'panel24.json.gz'
    raw=path.read_bytes();plain=gzip.decompress(raw)
    d=json.loads(plain)
    need(trial24.canonical(d)==plain,'serialized data')
    result=replay(d)
    result['receipt_sha256']=sha(raw)
    print(trial24.canonical(result).decode('ascii'))
if __name__=='__main__':main()
