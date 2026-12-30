"""Exhaustive small ledgers, insertion order and mutation tests. No network."""
from pathlib import Path
import sys,itertools,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit90 as z
from audit90 import need
from collections import Counter
def reject(f,*a):
    try:f(*a)
    except ValueError:return
    raise AssertionError('bad case accepted')
def small():
    n=0;windows=0
    # Exhaust all multiplicities 0..2 at four nearby timestamps, then gaps
    # and endpoints straddling the exact one-receipt duration limit.
    for times in [(0,1,2,3),(0,1,22,23),(1,23,45,67),(2,3,60,89)]:
        for m in itertools.product(range(3),repeat=len(times)):
            seq=[t for t,x in zip(times,m) for _ in range(x)]
            stop=times[-1]+4
            for start in (0,1,times[1]):
                best=0
                for width in range(1,stop-start+1):
                    truth=Counter(sum(t-width<k<=t for k in seq) for t in range(start+width,stop+1))
                    fast=z.histogram(seq,start+width,stop,width)
                    need(fast==truth,'integer endpoints')
                    windows+=sum(truth.values())
                    if max(truth)*z.UNIT>=width*z.RATE:best=width
                need(best==z.longest(seq,start,stop),'longest')
                n+=1
    return n,windows
def freeze():
    raw=(z.HERE/'aggregate90.json').read_bytes()
    n=0
    for path in (('full_history_watts',),('independent_settlement',),('intervals','fixed',2),
            ('hist','earlier','confirmed',1,-1),('spans','whole','longest'),
            ('intervals','prior_day',5),('spans','observation','rows',3,1),
            ('hist','common','accepted',0),('hist','old_version','all_replies',1,3),
            ('intervals','observation',8),('intervals','last',3)):
        d=json.loads(raw);p=d
        for k in path[:-1]:p=p[k]
        p[path[-1]]=(p[path[-1]] or 0)+1
        reject(z.check,d)
        n+=1
    return n
def faults(raw):
    # Mutations are tested against structural checks without relying on the file digest.
    scenarios=[
        (1,('events',534,1),1),(1,('events',534,0),261717),
        (0,('v',),'v2.23.0'),(0,('a',),-70),(2,('jobs',),0),
        (0,('reports',0,2),9999),(0,('reports',0,3),0.5),
        (0,('reports',0,4),1),(0,('reports',0,5),-1),
        (0,('reports',0,0),1),(39,('a',),0),
        (54,('events',0,0),718151),(54,('a',),718152),
        (54,('reports',-1,0),755666),(54,('reports',0,3),True)]
    for i,path,bad in scenarios:
        d=json.loads(raw);p=d['parts'][i]
        for k in path[:-1]:p=p[k]
        p[path[-1]]=bad
        reject(z.validate,d)
    return len(scenarios)
def main():
    need(len(sys.argv) in (1,2),'optional projection')
    print('Independent brute force',*small(),'public mutations',freeze())
    if len(sys.argv)==2:
        b=gzip.decompress(Path(sys.argv[1]).read_bytes())
        need(z.digest(b)==z.SNAPSHOT,'projection')
        print('Private structural mutations',faults(b))
if __name__=='__main__':main()
