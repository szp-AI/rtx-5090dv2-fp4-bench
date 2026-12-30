"""Two separate acquisitions with identical binaries and grid geometry."""
from pathlib import Path
import sys,json,hashlib
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r99').is_dir() else HERE.parent/'release'
R97='965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb'
ROUTE='df49ff345cd88c082c95002556c2497794783eea1bc4796ceebae61e5cfeac2d'
R99='7a969b63b3db559c70d26f89869083936f375727c93743613ab05a537c5cae85'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sealed(folder,h):
    def read(k,h):
        f=ROOT/folder/k
        need(Path(k).name==k and f.is_file() and not f.is_symlink(),'file')
        buf=f.read_bytes();need(digest(buf)==h,'hash '+k)
        return buf
    for row in read('SHA256SUMS',h).decode('ascii').splitlines():
        a,b=row.split('  ');read(b,a)
sealed('r97',R97);sealed('r99',R99)
sys.path[:0]=[str(k) for k in (HERE,ROOT/'r97',ROOT/'r99')]
import plan97 as witness,select99,labels99,route101
from plan97 import p as old
from plan96 import d,columns,score87,probe92,MODES,TIMES
BASE=['q0','xv32O3']
NEW=['s04','s08','s16','s32','alt8','grp8']
TAGS=BASE+NEW
PAIRS=[[b,a] for a in NEW for b in BASE]
WORDS=d.WORDS
def source():
    return {k:digest((HERE/k).read_bytes()) for k in
       ['route101.py','plan101.py','verify101.py','proof101.py','effects101.py','run101.py','study101.py']}
def arms():
    control=d.schema()['arms']
    out={k:control[k] for k in BASE}
    selected=json.loads((ROOT/'r99/selection99.json').read_bytes())['chosen']
    need(set(selected)==set(NEW)==set(select99.PICKS),'set')
    for tag in NEW:
        v=selected[tag]
        rows,cols,parts,seq,size,opt=v['case']
        f=rows*cols
        need(size==128 and opt=='-O3' and parts in (4,8,16,32) and f in (1,2),'shapes')
        grid=v['grid'];nt=v['threads']
        out[tag]=dict(case=v['case'],image=v['digest'],reg=v['registers'],grid=grid,nt=nt,width=f,
            warps=grid*nt//32,parts=parts,final_adds=WORDS*(parts-1))
    need(len({v['image'] for v in out.values()})==8,'images')
    for k,v in out.items():
        need(v['grid']*v['nt']==32*v['warps'] and v['nt']==(128 if k=='q0' else 256) and v['grid']%170==0,'geometry')
        need(v['width']*v['warps']==32640 and 32640*65536==d.INST and d.INST*32768==d.OPS,'work')
        need(v['nt']*v['reg']<=65536,'resource')
    return out
def capacity(q,obs):
    need(type(obs) is dict and set(obs)==set(TAGS),'capacity keys')
    caps={}
    for k,v in q['arms'].items():
        n=obs[k];nt=v['nt']
        need(type(n) is int and 0<n*nt<=1536 and n*nt*v['reg']<=65536,'capacity')
        if k in BASE:need(170*n==v['grid'],'control')
        else:need(170*n<v['grid'],'multiple waves')
        caps[k]=n*nt//32
    return caps
def proof():
    a=arms()
    q=witness.payload()
    cross=[v['hashes'] for v in q['cases']]
    markers=json.loads((ROOT/'r99/labels99.json').read_bytes())
    rows=[]
    for i in range(16):
        for n in (1,32768):
            for j,k in enumerate(TAGS):
                rows.append(['short' if n==1 else 'long',i,j,k,a[k]['grid'],a[k]['nt'],n,cross[i][2+int(n>1)]])
    for j,k in enumerate(NEW):
        v=a[k];t=v['parts']
        ref=next(z for z in markers['rows'] if z['parts']==t)
        need(ref['params']==labels99.markers(t),'parameters')
        for u,h in zip(ref['params'],ref['output_digests'],strict=True):
            rows.append(['marked',16,j,k,v['grid'],v['nt'],u,h])
    raw=(HERE/'route101.json').read_bytes()
    need(digest(raw)==ROUTE,'source indices')
    samples=json.loads(raw)['samples']
    need([(v['segment'],v['index']) for v in samples]==route101.COORDS,'planes')
    for i,v in enumerate(samples,17):
        for n in (1,32768):
            for j,k in enumerate(TAGS):
                rows.append(['addr_short' if n==1 else 'addr_long',i,j,k,a[k]['grid'],a[k]['nt'],n,v['hashes'][2+int(n>1)]])
    need(len(rows)==len(set(map(tuple,rows)))==717,'numeric checks')
    return dict(r97=R97,r99=R99,route=ROUTE,arms=a,order=rows,
        inputs=[v[:2] for v in cross]+[markers['inputs']]+[v['hashes'][:2] for v in samples],
        words=WORDS,speed_credit=0)
def layout():
    for i in range(3):
        for j,v in enumerate(TAGS):yield ('layout' if not i else 'warm',i,j,v)
def balanced(i):
    return [TAGS[old.TAGS.index(t)] for t in old.balanced(i)]
def probes(i):
    need(0<=i<6,'input')
    for turn in range(24):
        step=(1,5,7,11)[(turn+i)%4]
        for j in range(12):
            yield turn*12+j,(i+5*turn+j*step)%12
def profiles():
    out=[]
    for i in range(6):
        h=balanced(i)[:8]
        out.append(dict(index=3+i,mode='EATRW',tags=h+h[::-1]))
    return out
def order(bits):
    need(len(bits)==1728 and all(type(b) is int and b in (0,1) for b in bits),'choices')
    yield from layout()
    for i in range(6):
        for j,t in enumerate(balanced(i)):yield ('plain',3+i,j,t)
        for j,k in probes(i):yield ('draw',3+i,j,PAIRS[k][bits[288*i+j]])
    for group in profiles():
        for j,k in enumerate(group['tags']):yield ('profiled',group['index'],j,k)
def schema():
    prev=old.schema()
    need(digest(enc(prev))==witness.R96_PLAN,'R96')
    for i in range(6):
        x=list(probes(i))
        need([k for k,_ in x]==list(range(288)) and all(sorted(j for t,j in x if t//12==r)==list(range(12)) for r in range(24)),'draws')
    return dict(proof=digest(enc(proof())),r96=witness.R96_PLAN,arms=arms(),tags=TAGS,outputs=prev['outputs'],
        controls=BASE,pairs=PAIRS,order=profiles(),draws=[list(probes(i)) for i in range(6)],
        plain=[balanced(i) for i in range(6)],clocks=TIMES,metrics=columns('EATRW'),ops=d.OPS,
        instructions=d.INST,words=WORDS,rule=dict(prev['rule'],contrasts=36),continuous=False)
def manifest():
    for i in (0,1):
        x=list(order([i]*1728))
        need(len(x)==len(set(x))==2232 and Counter(v[0] for v in x)==dict(layout=8,warm=16,plain=384,draw=1728,profiled=96),'order')
    need(not probe92.sufficient(94) and probe92.sufficient(95),'threshold')
    q=schema()
    return dict(proof=q['proof'],schema_sha256=digest(enc(q)),validation=717,launches=2232,
        checked_words=(717+2232)*WORDS,held_out=1728,scored_per_pair=144,exact_tensor=96*d.INST,duration=None)
if __name__=='__main__':print(manifest())