"""Exercise bindings after decompression, independently of file digests."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from basis98 import DIGEST,capture,recover,need,enc
from joint98 import make
def cases(n,d):
    width=1 if n==65 else 3
    g=next(i for i,r in enumerate(d['groups']) if r and len(r['metrics'])>=3)
    s=(g*width+width//2)*16+12
    v=d['groups'][g]
    p=['groups',g]
    r=['rows',s]
    tests=[]
    def add(prefix,key,x):tests.append([prefix+key,x])
    for k in ('after_release','complete','final_check'):add([],[k],False)
    for k,x in (('manual',False),('dropped',1),('passes',2)):add(p,[k],x)
    for k in range(3):
        add(p,['metrics',k],v['metrics'][(k+1)%3])
        add(p,['raw',0,'counters',k],-1)
        add(p,['raw',0,'counters',k],v['raw'][0]['counters'][k]+0.5)
        add(p,['raw',0,'counters',k],0)
    add(p,['raw',0,'counters',1],v['raw'][0]['counters'][0]+1)
    add(p,['raw',0,'counters',2],v['raw'][0]['counters'][2]+1)
    add(p,['raw',1,'name'],v['raw'][0]['name'])
    add(p,['event_ns',0],v['event_ns'][0]+100)
    add(p,['planned',0],v['planned'][1])
    for k,x in [('slot',3),('tag','other'),('phase','plain'),('index',10),('words',42),
                ('errors',1),('boundaries',False),('include_start',0),('checked_ns',0),
                ('wall_ns',1),('event_ns',1)]:add(r,[k],x)
    if width==1:
        ctrl=next(i for i,y in enumerate(d['rows']) if y['phase']=='plain' and
          all(y[k]==d['rows'][s][k] for k in ('tag','slot','index')))
        add(['rows',ctrl],['tag'],d['rows'][ctrl+1]['tag'])
    else:
        for t in (-16,16):
            add(['rows',s+t],['tag'],d['rows'][s+t+1]['tag'])
    return tests
def main():
    out=[]
    for n in DIGEST:
        d=capture(n);before=recover(n,d)
        for path,x in cases(n,d):
            target=d
            for k in path[:-1]:target=target[k]
            k=path[-1];old=target[k]
            need(x!=old,'no change')
            target[k]=x
            try:recover(n,d)
            except (ValueError,KeyError):pass
            else:raise AssertionError(path)
            finally:target[k]=old
            out.append([n,path,x])
        need(recover(n,d)==before,'restored')
    need(len(out)==107,'case count')
    if sys.argv[1:]==['--pipe']:print(enc(out).decode());return
    doc=make()
    for q in doc['clocks'].values():
        for model in q['models'].values():
            need(0<model['direct']['raw']<=model['same']['active']<=model['mixed'],'order')
            need(model['mixtures']==1248**2 and model['hits'][-1]==0 and model['mixed']<3352*10**6,'finite comparison')
            need(max(model['omit'])<=model['mixed']==model['mixed_with_E_only'],'subsets')
        need(q['unpaired']['admissible'] is False and q['unpaired']['product']>3352*10**6,'separation')
    print('Altered captures rejected',len(out))
if __name__=='__main__':main()
