"""Freeze an unprofiled comparison of six R82 images against two controls."""
from pathlib import Path
from collections import Counter
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from fresh83 import ROOT,need,pin,sealed
from order83 import SIZES,MODES,TAGS,BASE,NEW,groups,check,warm,schedule
R78='f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498'
R82='9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f'
INPUTS='c74aa7d78d158cd4c48605ad9b024a03fc56ff66e0f0e5417b2f321b735d0739'
R86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0'
R87='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be'
sealed('r86',R86)
sealed('r87',R87)
pin(ROOT/'r86/inputs86.json',INPUTS)
sys.path.insert(0,str(ROOT/'r87'))
import score87
need(score87.TAGS==TAGS,'arm ordering')
sealed('r78',R78)
sealed('r82',R82)
sys.path[:0]=[str(ROOT/'r78'),str(ROOT/'r82')]
import plan78 as prior, choose82
from plan78 import d,enc,digest,columns
def sources():
    return {f:digest((HERE/f).read_bytes()) for f in ['fresh83.py','order83.py','plan83.py','run83.py','study83.py']}
def data():
    obj=json.loads(pin(HERE/'inputs83.json',INPUTS))
    rows=obj['samples']
    need(len(set(obj['seeds']))==len(rows)==9 and obj['device_run'] is False,'fresh')
    need(all(x['words']==d.WORDS and x['rounds']==(32768 if i else 1) and x['errors']==0
        and len(x['input_sha256'])==2 for i,x in enumerate(rows)),'input fields')
    need(len({x['output_sha256'] for x in rows})==9,'distinct')
    return obj
def shape(arm,n):
    if arm in BASE:return (510,128) if arm=='q0' else (1020,256)
    need(arm in NEW and n in SIZES,'rotation')
    return 130560//n,n
def schema():
    q=prior.schema();obj=data()
    need(not set(q['data']['seeds'])&set(obj['seeds']),'old seed')
    arms=dict(q['arms'])
    for k,(v,x,order) in choose82.picks().items():
        arms[k]=dict(width=8,warps=4080,reg=v['registers'],grid=510,nt=256,
            image=v['cubin_sha256'],ptx=v['ptx_sha256'],source=v['unit_sha256'],case=v['case'],route=order)
    need(set(arms)==set(TAGS) and len({v['image'] for v in arms.values()})==8,'arms')
    for k,v in arms.items():
        for n in SIZES:
            grid,nt=shape(k,n)
            need(grid*nt==32*v['warps'] and grid%170==0 and (grid//170)*nt*v['reg']<=65536,'allocation')
            need(v['width']*v['warps']*65536==d.INST and d.INST*32768==d.OPS,'work')
    return dict(arms=arms,tags=TAGS,nt=SIZES,r82=R82,r78=R78,input_hash=INPUTS,words=d.WORDS,
        r86=R86,r87=R87,sensitivity=score87.POLICY,
        ops=d.OPS,instructions=d.INST,order=check(groups()),controls=BASE,primary='plain',
        metrics=columns('EATRW'),clocks=['wall_ns','inside_ns','event_ns'],
        advance=dict(min_ratio='1.02244',min_TOPS='2311.7824',min_inputs=5,omit_one=True,
                     axes=['index','row','column','rank']),continuous=False)
def manifest():
    spec=schema()
    labels=list(schedule(spec))
    need(Counter(v[0] for v in labels)==dict(layout=24,warm=48,plain=1152,profiled=288),'volume')
    need(len(set(labels))==len(labels),'associations')
    return dict(schema_sha256=digest(enc(spec)),launches=len(labels),words=len(labels)*d.WORDS,
        profile_ranges=288,exact_tensor=288*d.INST,duration=None)
if __name__=='__main__':print(enc(manifest()).decode())
