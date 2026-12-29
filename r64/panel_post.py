"""Reproduce R62 exactly, then describe screening, readback and same-input subsets.
Additional subset comparisons never override the predeclared decision.
"""
from pathlib import Path
from fractions import Fraction
import hashlib,json,sys,gzip
here=Path(__file__).resolve().parent
core=(here.parent if (here.parent/'r62').is_dir() else here.parent/'release')/'r62'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,why):
    if not ok:raise ValueError(why)
manifest=(core/'SHA256SUMS').read_bytes()
need(sha(manifest)=='1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7','protocol')
for row in manifest.decode('ascii').splitlines():
    h,f=row.split('  ')
    need(f==Path(f).name and sha((core/f).read_bytes())==h,'source')
sys.path.insert(0,str(core))
import trial12,audit12
def replay(doc):
    q=trial12.frozen()
    audit=audit12.replay(q,doc)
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
            work=trial12.protocol.OPS*n
            return dict(launches=n,ns=sum(t[name] for t in sub),with_checks_ns=full,
                    tops=float(trial12.protocol.speed(sub,name)),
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
    path=Path(sys.argv[1]) if len(sys.argv)>1 else here/'panel12.json.gz'
    raw=path.read_bytes();plain=gzip.decompress(raw)
    d=json.loads(plain)
    need(trial12.canonical(d)==plain,'serialized data')
    result=replay(d)
    result['receipt_sha256']=sha(raw)
    print(trial12.canonical(result).decode('ascii'))
if __name__=='__main__':main()
