"""Detect unchanged destination bytes on a specified fresh write. No device access."""
from pathlib import Path
from collections import Counter
import sys,math,json,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scan135 import HERE,ROOT,need,digest,pinned,wire
SEAL='224e244dedd95a5a00634d40dddde594806a15b7f9cb30b80966c7a39f754645'
WORDS=4177920
OLD=112
def fp(v):return struct.unpack('<f',v)[0]
def pack(x):
    data=struct.pack('<f',x)
    need(math.isfinite(x) and fp(data)==x,'inexact FP32 reference')
    return data
def fill(t):return abs(fp(bytes([t])*4))
def candidates():return [t for t in range(256) if math.isfinite(fill(t)) and fill(t)>=fill(OLD)]
def witness(number,token,missing):
    ref=pack(number)
    data=bytearray([token])*4
    for i,b in enumerate(ref):
        if not missing>>i&1:data[i]=b
    return bytes(data)==ref
def source():
    raw=(HERE/'bytes135.json').read_bytes()
    need(digest(raw)==SEAL,'reference data')
    return json.loads(raw),pinned()
def verify_hist(x):
    need(x['device'] is False and x['words']==WORDS,'scope')
    outputs=x['outputs'];groups=x['uses']
    need(len(outputs)==172 and {k:sum(m for h,m in g) for k,g in groups.items()}==
         {'105':678,'116':230,'basis':717,'partial':24,'profile':9},'coverage')
    need({h for items in groups.values() for h,m in items}==set(outputs),'all targets')
    for h,parts in outputs.items():
        need(len(h)==64 and len(parts)==4,'record')
        for pairs in parts:
            keys=[b for b,n in pairs]
            need(keys==sorted(set(keys)) and all(type(b) is type(n) is int and 0<=b<=255 and n>0 for b,n in pairs)
                 and sum(n for b,n in pairs)==WORDS,'position histogram')
        need(max(b&127 for b,n in parts[3])<=105,'final magnitude')
    return {h:{b for group in parts for b,n in group} for h,parts in outputs.items()}
def first_bytes(h,frequencies,x):
    # Each final float is reused with one of five positive dyadic factors.
    old=[Counter() for _ in range(4)]
    early=set()
    for u,n in frequencies:
        raw=struct.pack('<I',u)
        for i,b in enumerate(raw):old[i][b]+=n
        for r in set(x['first'].values()):early.update(pack(fp(raw)*r/32768))
    need(all(o==dict(v) for o,v in zip(old,x['outputs'][h],strict=True)),'full words agree with byte counts')
    return early
def palette(x,d):
    fresh=verify_hist(x)
    profiles={h for h,n in x['uses']['profile']}
    need(len(profiles)==9 and len(profiles&x['chains'].keys())==8 and len(x['chains'])==24,'chained outputs')
    need(x['first']==dict(c16=2048,c24=1360,c31=1056,c32=1024,c64=512,d32=1024),'first launches')
    final=set().union(*fresh.values())
    need(set(range(256))-final=={33} and fill(33)<1e-15 and fp(pack(1+0.0))==fp(struct.pack('<f',1+fill(33))),'small fill')
    for h,freq in x['chains'].items():fresh[h].update(first_bytes(h,freq,x))
    # All nine final references, including layout, and first writes of the eight long inputs.
    timed=set().union(*(fresh[h] for h in profiles))
    for n in d['possible_final']:
        timed.update(pack(n))
        for r in x['first'].values():timed.update(pack(n*r/32768))
        for j in d['units']:timed.update(pack(n*j/4096))
    options=[t for t in candidates() if t not in timed]
    return fresh,profiles,options
def derive(x,d):
    bytesets,profiles,options=palette(x,d)
    uses=Counter()
    for k,v in x['uses'].items():
        if k!='profile':uses.update(dict(v))
    need(len(uses)==163 and not (uses.keys()&profiles) and sum(uses.values())==1649,'unscored checks')
    rank=sorted((sum(n for h,n in uses.items() if v in bytesets[h]),v) for v in options)
    need(rank==[(66,123),(364,118)],'selection')
    (hits,main),(_,alternate)=rank
    extra=sorted(h for h in uses if main in bytesets[h])
    need(len(extra)==17 and all(alternate not in bytesets[h] for h in extra),'alternate coverage')
    def matches(h,token):return sum(dict(row).get(token,0) for row in x['outputs'][h])
    rows={}
    for name,g in x['uses'].items():
        for h,n in g:
            token=alternate if h in extra else main
            need(token not in bytesets[h] and matches(h,token)==0,'unchanged byte')
        rows[name]=dict(references=len(g),uses=sum(n for h,n in g),
                        switches=sum(n for h,n in g if h in extra),
                        old_bytes=sum(n*matches(h,OLD) for h,n in g),new_bytes=0)
    before=sum(row['old_bytes'] for k,row in rows.items() if k!='profile')
    need(before==69235464 and rows['profile']['old_bytes']==1045840,'old opportunities')
    example=x['intermediate']
    anchor=json.loads((ROOT/'r112/prefix112.json').read_bytes())['results'][0]['returned']['6']
    c=example['counts']
    need(example['anchor']==anchor and len(c)==256 and sum(c)==6*WORDS*4 and min(c)>0,'R113 limit')
    masks=[]
    for t in [OLD,main,alternate]:
        cases=[(v,j) for v in d['possible_final'] for j in range(1,16) if witness(v,t,j)]
        masks.append(dict(token=t,identical=cases,changed=510-len(cases)))
    need(masks[0]['identical']==[(-245760,4),(245760,4)] and all(x['changed']==510 for x in masks[1:]),'example')
    return dict(hardware=False,throughput=None,retained=SEAL,original=OLD,primary=main,secondary=alternate,
                primary_uses=sum(uses.values())-hits,secondary_uses=hits,exceptions=extra,
                strong_tokens=candidates(),timed_tokens=options,classes=rows,old_proof_bytes=before,
                intermediate_counts=[c[OLD],c[main],c[alternate]],sample_mask_cases=masks)
def calculate():return derive(*source())
def validate():
    expected=calculate()
    need(wire(expected)==(HERE/'policy135.json').read_bytes(),'policy')
    return expected
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    if sys.argv[1]=='--write':
        with (HERE/'policy135.json').open('xb') as f:f.write(wire(calculate()))
    out=validate()
    print('CPU only, byte patterns',out['timed_tokens'],'exception uses',out['secondary_uses'])
