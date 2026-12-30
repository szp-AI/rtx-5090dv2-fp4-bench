"""Export fixed CPU reference plans or check the exact full-time budget. No device code."""
from pathlib import Path
from fractions import Fraction
from math import ceil,floor
from argparse import ArgumentParser
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fresh107 as f
from fresh107 import need,enc,sha,HERE,OPS,W,NS,SECONDS,TARGET,N
def plans():
    raw=(HERE/'decks107.json').read_bytes()
    need(sha(raw)=='8f284ae66871c6187c0743f7031900dc75986a385c3c05b98ae5da2ca6c0f778','manifest')
    d=json.loads(raw)
    out=list(f.old.PLANS)
    for item in d['decks']:
        q=item['plan']
        need(f.validate_plan(q).hex()==item['context'],'reference header')
        out.append(q)
    need(len(out)==4 and all(len(set(v[key] for v in out))==4 for key in ('id','seed','nonce')),'diversity')
    return dict(zip(('r40','r66','new-a','new-b'),out,strict=True))
def export(folder):
    items=plans()
    folder.mkdir(exist_ok=False)
    for name,item in items.items():
        file=folder/(name+'.json')
        with file.open('xb') as dest:dest.write(enc(item)+b'\n')
        need(enc(json.loads(file.read_bytes()))==enc(item),'plan write')
    print('Host reference plans only',*items)
def budget():
    need(OPS==2*128*W*65536 and W==4177920 and TARGET==3352 and N==16,'work unit')
    goal=Fraction(TARGET*10**12,NS*OPS)
    start=SECONDS*NS
    stop=start+3*NS-1
    n0=N*ceil(goal*start/N)
    n1=N*ceil(goal*stop/N)
    bands=[]
    for n in range(n0,n1+N,N):
        first=max(start,1+floor((n-N)/goal))
        last=min(stop,floor(n/goal))
        for point in (first,last):
            need(start<=first<=last<=stop and (n-N)*OPS<point*1000*TARGET<=n*OPS,'integer budget')
        need(first==(start if not bands else start+bands[-1][2]+1),'adjacent intervals')
        bands.append([n,first-start,last-start])
    need(bands[-1][-1]==stop-start and sum(b-a+1 for _,a,b in bands)==3*NS,'boundaries')
    shots=2*(f.PERIODS['pilot'][1]-f.PERIODS['pilot'][0])
    threshold=Fraction('2311.7824')
    limit=ceil(Fraction(shots*OPS,1000)/threshold)-1
    need(limit*23117824<10*shots*OPS<=(limit+1)*23117824,'strict comparison')
    return dict(window_seconds=SECONDS,minimum_count=ceil(goal*start),full_interval_group_bands_ns=bands,
      band_columns=['jobs','first_extra_ns','last_extra_ns'],pilot_jobs=shots,pilot_last_ns=limit,
      fixed_windows={str(x):ceil(goal*x*NS) for x in (1,10,60,300,900,1800)},projected_only=True)
def report():
    import route107 as ro
    data=ro.supported()
    result=budget()
    result['programs']=sha(enc(data))
    result['screens']=ro.bounds()
    groups={}
    for n in sorted(ro.FAMILIES):
        active=[q for q in data if q['study']==n]
        groups[str(n)]=dict(images=len(set(v['image'] for v in active)),
            settings=[[q['tag'],q['threads'],q['grid'],q['reg'],len(q['args'])] for q in active])
    result['groups']=groups
    return result
if __name__=='__main__':
    ap=ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--export',type=Path)
    mode.add_argument('--write',action='store_true')
    mode.add_argument('--verify',action='store_true')
    args=ap.parse_args()
    if args.export:export(args.export)
    else:
        plans()
        data=enc(report())+b'\n'
        path=HERE/'limits107.json'
        if args.write:
            with path.open('xb') as dest:dest.write(data)
        if args.verify or args.write:
            need(path.read_bytes()==data,'boundaries and candidate list')
        print(data.decode().strip())
