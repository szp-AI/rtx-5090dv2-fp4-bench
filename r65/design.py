"""Single-launch comparisons. No device access in this module."""
from pathlib import Path
from itertools import permutations
from collections import Counter
import json,hashlib,sys
here=Path(__file__).resolve().parent
base=here.parent if (here.parent/'r61').is_dir() else here.parent/'release'
def need(q,s):
    if not q:raise ValueError(s)
def digest(b):return hashlib.sha256(b).hexdigest()
def enc(x):return json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')
def pin(f,h):
    b=f.read_bytes()
    need(not f.is_symlink() and digest(b)==h,'source check '+f.name)
    return b
anchors={
 'r61':'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542',
 'r62':'1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7',
 'r63':'31f3e01622183d4ce6a7de967240aba4ffd37173a2974691ec749d5d946da01f'}
loader_digest='8114be9368ffa02a3eec990de07f2891dfd7638478791ba6655c7a1bf9c1a660'
def dependency_files():
    for folder,h in anchors.items():
        root=base/folder
        for line in pin(root/'SHA256SUMS',h).decode('ascii').splitlines():
            sha,rel=line.split('  ')
            need(rel==Path(rel).name,'not a flat dependency')
            pin(root/rel,sha)
def read(path):return json.loads(path.read_bytes())
TAGS=['q0','c8x64','p16t0321u32','xv32O3']
MODES=['none','M','W','P','I','S']
NAMES={'E':'sm__cycles_elapsed','A':'sm__cycles_active','T':'sm__inst_executed_pipe_tensor',
       'R':'smsp__warps_eligible','W':'smsp__warps_active','M':'smsp__warps_issue_stalled_math_pipe_throttle',
       'P':'sm__pipe_tensor_cycles_active','I':'sm__issue_active','S':'smsp__warps_issue_stalled_short_scoreboard'}
WIDTH=[16,4,12,24]
WORDS=510*8192
OPS=2*WORDS*128*65536
INST=OPS//32768
def columns(k):return [] if k=='none' else [NAMES[j]+'.sum' for j in 'EATR'+k]
def schema():
    dependency_files()
    a,b,c=(read(base/f) for f in ('r61/host.json','r62/targets.json','r63/targets24.json'))
    arms={}
    for key,plan,width in zip(TAGS,[a,a,b,c],WIDTH,strict=True):
        v=plan['arms'][key]
        n=v['nt'];warps=n*v['grid']//32
        need(n%32==0 and warps*width==32640 and warps*width*65536==INST,'work')
        need(v['image'] and v['reg']*n<=65536,'resources')
        arms[key]=dict(**v,width=width,warps=warps)
    need(len({v['image'] for v in arms.values()})==4,'different images')
    for plan in (b,c):
        for key in ['reg','nt','image','grid','source','ptx']:
            need(arms['q0'][key]==plan['arms']['q0'][key],'q0 identity')
    need([arms[t]['reg'] for t in TAGS]==[134,40,116,190],'registers')
    return dict(arms=arms,metrics={k:columns(k) for k in MODES},data=a['inputs'],
                order=order(),ops=OPS,instructions=INST,words=WORDS,dependencies=anchors,
                range_helper_lf=loader_digest,profiling_only=True,continuous_test=False)
def order():
    groups=[]
    latin=(0,1,5,2,4,3)
    for i,tail in enumerate(permutations(TAGS[1:])):
        ring=[TAGS[0],*tail]
        tags=[x for k in range(4) for x in ring[k:]+ring[:k]]
        for j in latin:
            mode=MODES[(i+j)%6]
            groups.append(dict(index=i+3,mode=mode,tags=tags))
    need(len(groups)==36,'groups')
    all_orders=Counter(permutations(TAGS))
    for label in MODES:
        subset=[t for t in groups if t['mode']==label]
        need(len(subset)==6 and {t['index'] for t in subset}==set(range(3,9)),'input use')
        need(Counter(tuple(t['tags'][p:p+4]) for t in subset for p in range(0,16,4))==all_orders,'permutations')
        for d in subset:
            for slot in range(4):need(Counter(d['tags'][slot::4])==Counter(TAGS),'slots')
    for j in range(6):need(Counter(x['mode'] for x in groups[j::6])==Counter(MODES),'positions')
    transitions=Counter((groups[j-1]['mode'],t['mode']) for j,t in enumerate(groups) if j%6)
    need(transitions==Counter(permutations(MODES,2)),'within-input order')
    return groups
def capacity(spec,caps):
    need(set(caps)==set(TAGS),'capacity map')
    out={}
    for k,a in spec['arms'].items():
        n=caps[k];threads=a['nt']
        need(type(n) is int and 0<n*threads<=1536 and n*threads*a['reg']<=65536,'capacity bound')
        need(n*170>=a['grid'],'device cannot fit this grid in one wave')
        out[k]=n*threads//32
    return out
def manifest():
    plan=schema()
    need(OPS==70093866270720 and INST==2139095040 and WORDS==4177920,'constants')
    return dict(plan_sha256=digest(enc(plan)),groups=len(plan['order']),per_mode=96,per_image_mode=24,
                unprofiled=96,profiled=480,layout=4,warm=8,full_output_words=588*WORDS,
                tensor_per_full_launch=INST,diagnostic=True)
if __name__=='__main__':
    need(not sys.argv[1:],'no arguments')
    print(enc(manifest()).decode())
