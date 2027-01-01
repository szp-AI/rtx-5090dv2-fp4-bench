"""Decode balanced, matched, offline host prefill measurements. All values in ns."""
from pathlib import Path
from itertools import permutations
from collections import Counter
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base138 import need,sha,enc,HERE,sources
from fill138 import STRIDE,BODY
CONDITIONS=['byte','word','xor']
ORDER=[list(v) for v in permutations(range(3))]
SIZES=[8,8,8]+[352]*6
def sequence():
    # U = 8 layout jobs, 16 warm-ups, 6*(64 + 288) comparisons, 6*16 hardware profiles.
    return [i for i,n in enumerate(SIZES) for _ in range(n)]+[i for i in range(3,9) for _ in range(16)]
def order(j,repeat):
    need(repeat in (0,1),'direction')
    values=ORDER[j%6]
    return values[::-1] if repeat else values
def describe(values):
    s=sorted(values)
    need(s and all(type(x) is int and 0<x<10**9 for x in s),'positive duration')
    n=len(s)
    return dict(n=n,total=sum(s),median_x2=s[(n-1)//2]+s[n//2],p95=s[(95*n-1)//100],high=s[-1])
def compare(values):
    stats={label:describe([x[i] for x in values]) for i,label in enumerate(CONDITIONS)}
    for i,label in enumerate(CONDITIONS[1:],1):
        stats[label].update(faster=sum(a[i]<a[0] for a in values),saved=sum(a[0]-a[i] for a in values))
    return stats
def analyze(d):
    need(type(d) is dict and set(d)==set('kind version code hashes programs body length trials compare_bytes'.split()),'fields')
    need(d['kind']=='CPU prefill' and d['version']==138 and d['code']==sources() and d['programs']==CONDITIONS,'version')
    need(type(d['hashes']) is list and len(d['hashes'])==9 and
         all(len(x)==2 and all(len(h)==64 and set(h)<=set('0123456789abcdef') for h in x) for x in d['hashes']),'references')
    planned=sequence()
    need(len(planned)==2232 and d['body']==BODY and d['length']==STRIDE and
         d['compare_bytes']==2*3*len(planned)*STRIDE,'bytes')
    need(type(d['trials']) is list and len(d['trials'])==2,'two passes')
    reports=[]
    for turn,table in enumerate(d['trials']):
        need(type(table) is list and len(table)==len(planned),'schedule size')
        normalized=[];visits=Counter()
        for j,(item,index) in enumerate(zip(table,planned,strict=True)):
            need(type(item) is list and len(item)==5 and type(item[0]) is type(item[1]) is int and
                 item[0]==index and item[1]==ORDER.index(order(j,turn)),'input and order')
            route=ORDER[item[1]]
            visits[tuple(route)]+=1
            normalized.append([item[2+route.index(q)] for q in range(3)])
        need(set(visits.values())=={372} and len(visits)==6,'permutations')
        by_place=[];by_index=[]
        for col in range(3):
            seq=[]
            for x in range(3):
                seq.append(describe([table[j][col+2] for j in range(len(table)) if order(j,turn)[col]==x]))
            need(all(r['n']==744 for r in seq),'position')
            by_place.append(seq)
        for i in range(9):by_index.append(compare([r for r,key in zip(normalized,planned,strict=True) if i==key]))
        reports.append(dict(all=compare(normalized),position=by_place,inputs=by_index))
    return dict(rounds=reports,total_calls=2*3*len(planned),compared_bytes=d['compare_bytes'],gpu=None,throughput=None)
def read(path):
    raw=path.read_bytes()
    need(len(raw)<512000,'compressed length')
    v=gzip.decompress(raw)
    need(len(v)<1024000,'decompressed length')
    d=json.loads(v)
    need(v==enc(d),'canonical measurements')
    return dict(raw=sha(raw),summary=analyze(d))
if __name__=='__main__':
    v=read(HERE/'times138.json.gz')
    need((HERE/'summary138.json').read_bytes()==enc(v)+b'\n','same result')
    for j,t in enumerate(v['summary']['rounds']):print('Host only',j,t['all'])
