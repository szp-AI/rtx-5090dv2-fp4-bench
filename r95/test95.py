"""Reject altered ownership, dependencies, loop closures and control paths."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import piece,ARMS,coverage,need,enc
from flow95 import analyze,OM
from choose95 import BINS,load,stored
def reject(fn):
    try:fn()
    except (ValueError,IndexError,AssertionError,TypeError):return 1
    raise AssertionError('accepted mutation')
def main():
    changed=0
    for k in ARMS:
        a=[piece(k,j) for j in range(8)]
        coverage(a)
        for i in range(8):
            for j in [0,11,23]:
                b=deepcopy(a)
                b[i][j]=b[(i+1)%8][j]
                changed+=reject(lambda:coverage(b))
    catalog,paths=load()
    loops=0
    for k,i in BINS.items():
        q=catalog[i];u=q['case'][2]
        for j,(loop,h) in enumerate(zip(q['loops'],q['loop_sha256'],strict=True)):
            data=list(paths[h]);meta=loop.copy()
            def trial():return analyze(data,meta,q['registers'],u)
            expected=stored()['choices'][k]['paths'][j]
            del expected['warps']
            need(enc(trial())==enc(expected),'trace')
            seq=[j for j,s in enumerate(data) if s.startswith(OM)]
            first,last=seq[0],seq[-1]
            for n,replacement in [(len(data)-1,'@P0 BRA 0x0'),(first,'NOP'),(last,'MOV R0, R0'),
                    (seq[-2],data[seq[-2]].replace('168128','16864')),(data.index('WARPSYNC.ALL'),'NOP')]:
                old=data[n];data[n]=replacement
                try:changed+=reject(trial)
                finally:data[n]=old
            for n in [first,last]:
                old=data[n]
                for idx in (0,1,2,3,4,5):
                    fields=old[len(OM):].split(', ')
                    fields[idx]='R0' if fields[idx].split('.')[0]!='R0' else 'R4'
                    data[n]=OM+', '.join(fields)
                    try:changed+=reject(trial)
                    finally:data[n]=old
            for label in ('count','end','other','mma','pads'):
                meta[label]+=1
                try:changed+=reject(trial)
                finally:meta[label]-=1
            loops+=1
    print('Selected loops',loops,'rejected changes',changed)
if __name__=='__main__':main()
