"""Launch schedules for four independent FP4 jobs with the original R96 binaries and inputs."""
from pathlib import Path
from functools import lru_cache
from hashlib import sha256
from fractions import Fraction
from collections import Counter
from math import comb
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r139').is_dir() else HERE.parent/'release'
LOCKS={
  "61": "1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542",
  "64": "72ef3dd81c6180e9549dca62c6369bfb0e586dfc76b16a21dd08ab5a9a5a7f98",
  "96": "ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11",
  "97": "965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb",
  "117": "ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63",
  "122": "752f17403b38315e7a41d8c695c62dbddd373d5d0e844f0299bcc299f812dd64",
  "137": "87f5ba6fa1d23758289d90a5acde214abc1eb480adc5095e2fe52b2392cd5e6c",
  "138": "a718d7565dc2c42bc0817931e7368613da658f269d96e5cbab93f7cd8b6402fa",
  "139": "c50d7714cd727b4c3af976a8fd367f2f09a960eea2faf5e380257daec106f622",
  "140": "12eb6f5367f874fc696a266b1aa06cd80647b4876d391f5b91378faa60afd255"
}
def need(ok,label):
    if not ok:raise ValueError(label)
def sha(b):return sha256(b).hexdigest()
def locked():
    for k,digest in LOCKS.items():
        path=ROOT/('r'+k)
        f=path/'SHA256SUMS'
        need(not path.is_symlink() and not f.is_symlink() and sha(f.read_bytes())==digest,'frozen sources')
        for row in f.read_text('ascii').splitlines():
            h,name=row.split('  ')
            need(Path(name).name==name and not (path/name).is_symlink() and sha((path/name).read_bytes())==h,'dependency')
locked()
sys.path.insert(0,str(ROOT/'r139'))
import base139 as original
from base139 import enc
need(Path(original.__file__).resolve().parent==ROOT/'r139','source path')
HIGH=('a60','a69','xv32O3')
BASE='q0'
# A, S and P are the pure high grid, the serial mixture and the two independent streams.
TAGS=('Q',)+tuple(code+'/'+k for k in HIGH for code in 'ASP')
HOLD=tuple(range(3,9))
MS=('wall_ns','inside_ns','event_ns')
PACK=4
WORDS=4177920
INST=2139095040
OPS=70093866270720
K=OPS*PACK
COUNT=610
NOM=130
VOTE=322
def jobs(t):
    need(t in TAGS,'tag')
    if t=='Q':return [BASE]*4
    op,k=t.split('/')
    return [k,k if op=='A' else BASE,k,k]
def labels(k):
    need(k in HIGH,'choice')
    return ['Q','A/'+k,'S/'+k,'P/'+k]
def williams(tags,n):
    m=len(tags)
    need(m%2==0,'even square')
    return [tags[(n+((j+1)//2 if j%2 else -j//2))%m] for j in range(m)]
def balanced(tags):
    m=len(tags);square=[williams(tags,j) for j in range(m)]
    need(all(sorted(col)==sorted(tags) for col in square+list(zip(*square,strict=True))),'periods')
    edges=Counter((a,b) for row in square for a,b in zip(row,row[1:]))
    need(edges==Counter((a,b) for a in tags for b in tags if a!=b),'within-row predecessors')
    return square
def bundle(i):
    if not i:return [0]*4
    if i in (1,2):return [i,3-i]*2
    need(i in HOLD,'bundle')
    return [3+(i-3+j)%6 for j in (0,1,3,5)]
def initial():
    for phase,idx in [('layout',0),('warm',1),('warm',2)]:
        for tag in TAGS:yield (phase,idx,tag)
    for row,a in enumerate(balanced(TAGS)):
        for tag in a:yield ('qualify',1+row%2,tag)
def fixed(k):
    group=labels(k)
    for turn in range(8):
        for i in HOLD:
            for tag in williams(group,(turn+i-3)%4):
                yield ('fixed',i,tag)
def votes(k):
    group=labels(k)
    for turn in range(16):
        for j in range(6):
            i=HOLD[(j+turn)%6]
            for h in range(3):
                other=group[(j+turn+h)%3]
                yield (i,other,group[3])
def choose(row,bit):
    need(type(bit) is int and bit in (0,1),'assignment bit')
    return 'draw',row[0],row[1+bit]
def geometry(k,v):
    fields=['grid','nt','reg','image','width']
    card=dict(zip(fields,v,strict=True))
    registers=card['reg']*card['nt']
    need(0<registers<=65536 and card['nt']%32==0 and
         card['grid']*card['nt']//32*card['width']*65536==INST,'work and registers')
    card.update(min_registers=registers)
    return card
@lru_cache(None)
def plan():
    q=original.B.schema();proof=original.A.schema()
    need(q['ops']==OPS==INST*32768 and q['words']==WORDS and q['clocks']==list(MS)
         and len(q['outputs'])==len(set(q['outputs']))==9,'R96')
    arms={}
    for k in (BASE,*HIGH):
        row=q['arms'][k]
        need([row[x] for x in ('grid','nt','reg','image','width')]==proof['identity'][k],'R97')
        arms[k]=geometry(k,proof['identity'][k])
    registers={k:arms[k]['min_registers']+arms[BASE]['min_registers'] for k in HIGH}
    need(list(registers.values())==[61184,63744,65792],'paired raw footprints')
    need([x<=65536 for x in registers.values()]==[True,True,False],'resource control')
    need(all(len(set(bundle(i)))==4 for i in HOLD) and
         all(sorted(col)==list(HOLD) for col in zip(*(bundle(i) for i in HOLD),strict=True)),'balanced inputs')
    need(len(list(initial()))==NOM,'nomination length')
    order={}
    for k in HIGH:
        trials=list(votes(k));tail=list(fixed(k))
        need(len(tail)==192 and len(trials)==288 and NOM+len(tail)==VOTE and VOTE+len(trials)==COUNT,'run size')
        need(Counter(trials)==Counter({(i,t,labels(k)[3]):16 for i in HOLD for t in labels(k)[:3]}),'draw pairing')
        need(Counter(tail)==Counter({('fixed',i,t):8 for i in HOLD for t in labels(k)}),'fixed pairing')
        balanced(labels(k))
        order[k]=dict(fixed=tail,draw=trials)
    tail=sum(comb(96,r) for r in range(64,97))
    need(1000*tail<2**96<1000*(tail+comb(96,63)),'precommitted vote threshold')
    return dict(version=143,locks=LOCKS,inputs=q['outputs'],arms=arms,registers=registers,
        packets={t:jobs(t) for t in TAGS},initial=list(initial()),program=order,
        bundles=[bundle(i) for i in range(9)],clocks=MS,count=COUNT,launches=4*COUNT,
        numerical_words=4*COUNT*WORDS,packet_ops=K,per_job_tensor=INST,
        threshold=dict(margin_ns=2600000,rate_numerator=23117824,rate_denominator=10000,
            ratio_numerator=102244,ratio_denominator=100000,common_inputs=5,successes=64,
            assigned=96,tail_numerator=str(tail),tail_denominator=str(2**96)),
        continuous_result=None)
def verify():
    data=enc(plan())+b'\n'
    need((HERE/'plan143.json').read_bytes()==data,'plan bytes')
    return sha(data)
if __name__=='__main__':
    need(sys.argv[1:] in (['--freeze'],['--verify']),'plan action')
    if sys.argv[1:]==['--freeze']:
        with (HERE/'plan143.json').open('xb') as f:f.write(enc(plan())+b'\n')
    print('Two-stream plan',verify(),COUNT,'packets',plan()['numerical_words'],'FP32 words')
