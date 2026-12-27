"""Balanced screening with a duplicate q0 timing control. No drivers."""
from pathlib import Path
from fractions import Fraction
import hashlib,sys,itertools,json
root=Path(__file__).resolve().parent
release=root.parent if (root.parent/'r60').is_dir() else root.parent/'release'
cpu=release/'r60'
OPS=70_093_866_270_720
WORDS=4_177_920
FULL=32768
TIMERS=('wall_ns','event_ns')
CONTROLS=('q0','q0_repeat')
RECEIPT='acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96'
def need(v,k):
    if not v:raise ValueError(k)
def sha(v):return hashlib.sha256(v).hexdigest()
def locked(f,h):
    need(f.is_file() and not f.is_symlink(),'missing '+f.name)
    b=f.read_bytes()
    need(sha(b)==h,'changed '+f.name)
    return b
def prepared():
    manifest=locked(cpu/'SHA256SUMS','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708')
    names=[]
    for line in manifest.decode('ascii').splitlines():
        h,name=line.split('  ')
        locked(cpu/name,h);names.append(name)
    need(len(names)==23 and len(set(names))==23,'R60 inputs')
    sys.path.insert(0,str(cpu))
    import audit
    rows=audit.retained(audit.rebuild.recorded()[-1],True)
    sel={}
    for r in rows:
        w,u,s=r['case'];t='c'+str(w)+'x'+str(u)
        sel[t]=dict(grid=8160//w,nt=32*w,reg=40,blocks=48//w,case=r['case'],
                    image=r['cubin_sha256'],source=r['unit_sha256'],ptx=r['ptx_sha256'])
    q=audit.waves()['images']['q0']
    sel['q0']=dict(grid=510,nt=128,reg=134,blocks=3,case=[],image=q['cubin_sha256'],
        source=q['unit_sha256'],ptx=q['ptx_sha256'])
    locked(root/'q0.cu',sel['q0']['source'])
    need(len(sel)==len(set(x['image'] for x in sel.values()))==10,'arm count')
    return sel
def actual(t):
    return 'q0' if t=='q0_repeat' else t
def plan(arms,seeds):
    need(len(seeds)==len(set(seeds))==9 and all(type(v) is str and 2**63<=int(v)<2**64 for v in seeds),'seeds')
    names=sorted(arms)
    def order(n,keys):
        return sorted(keys,key=lambda k:sha((seeds[n]+'|'+k).encode()))
    init=[['layout',0,0,t,1] for t in names]+[['warm',1,0,t,1] for t in reversed(names)]
    selection=[]
    for n in (1,2):
        once=order(n,names+['q0_repeat'])
        selection.extend(['screen',n,j,t,4] for j,a in enumerate((once,once[::-1])) for t in a)
    hold=[]
    indices=sorted(range(3,9),key=lambda i:sha(seeds[i].encode()))
    for n,perm in zip(indices,itertools.permutations(('pick',*CONTROLS))):
        hold.extend(['holdout',n,j,t,4] for j,a in enumerate((perm,perm[::-1])) for t in a)
    return init+selection+hold
def speed(rows,key):
    need(key in TIMERS and rows and all(type(r[key]) is int and 0<r[key]<1400_000_000 for r in rows),'time')
    return Fraction(OPS*sum(x['count'] for x in rows),1000*sum(x[key] for x in rows))
def choose(rows,arms):
    # Minimize the slower of the two orientation totals. Do not consult holdout.
    def rank(t):
        q=[sum(r['wall_ns'] for r in rows if r['tag']==t and r['phase']=='screen' and r['side']==side) for side in (0,1)]
        need(min(q)>0,'missing side')
        return max(q),sum(q),t
    return min((t for t in arms if t!='q0'),key=rank)
def result(rows,pick):
    out={}
    for mode in ('screen','holdout'):
        part=[r for r in rows if r['phase']==mode]
        out[mode]={}
        for clock in TIMERS:
            criteria=[]
            for side in [0,1,None]:
                sample=[r for r in part if side is None or r['side']==side]
                rates={t:speed([r for r in sample if r['tag']==t],clock) for t in sorted({r['tag'] for r in sample})}
                q,q2=rates['q0'],rates['q0_repeat']
                w=rates[pick];p=Fraction(25561,25000)
                signals=[t for t,v in rates.items() if t not in CONTROLS and (v>Fraction('2311.78') or v>p*q)]
                criteria.append(dict(side=side,rate={k:float(v) for k,v in rates.items()},
                    picked_ratio=float(w/q),repeat_ratio=float(q2/q),signals=signals,
                    over_baseline=w>p*q,over_both=w>p*max(q,q2),over_absolute=w>Fraction('2311.78'),
                    over_fine=w>Fraction('2311.7824'),reaches_target=w>=3352))
            out[mode][clock]=criteria
    lines=[r for a in out['holdout'].values() for r in a[:2]]
    return dict(scores=out,selected=pick,screen_signal=any(q['signals'] for a in out['screen'].values() for q in a),
        heldout_signal=any(z['signals'] for z in lines),both_directions=all(z['signals'] for z in lines),
        target_all=all(z['reaches_target'] for z in lines),A_A_max_ratio_deviation=max(abs(z['repeat_ratio']-1) for z in lines),
        launches=sum(r['count'] for r in rows),words=sum(r['words'] for r in rows),qualification=False)
