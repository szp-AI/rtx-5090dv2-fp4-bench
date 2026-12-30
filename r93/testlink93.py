"""End-to-end, explicitly synthetic four-step test and altered precedence."""
from pathlib import Path
from copy import deepcopy
from contextlib import redirect_stdout
from unittest.mock import patch
from io import StringIO
import sys,base64,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import link93 as g,test93,testlink83 as t,guard93
from link93 import digest,enc,need,p,grade93
def build():
    _,_,proof,screen,base=t.fixture()
    key=p.rank(base['screen'])[0]
    need(key==['m2e',128],'screen')
    records=[proof,screen];stages=[];prev=None
    for stage in p.STAGES:
        doc=test93.metered(*key,stage)
        doc.update(screen=digest(screen),previous=prev)
        a=grade93.review_run(doc,stage,digest(screen),tuple(key),prev)
        rec=t.export(doc)
        a.update(stage=stage,screen=digest(screen),previous=prev,source_sha256=digest(rec))
        need(a['passes'] is True,'confirmation')
        stages.append(a);records.append(rec);prev=digest(rec)
    chain=dict(ranked_first=key,screen=digest(screen),stages=stages,eligible_long=True,new_speed_claim=False)
    return records,dict(base=base,confirmation=chain,verdict=g.validate(base,chain))
def arguments():
    # Exercise the wrapper's argument binding using a stand-in that never loads a driver.
    def wrapper():
        need(sys.argv==expected,'order')
    def dummy(first,second,stages):
        need(first==b'a' and second==b'b' and stages in [[],[b'c'],[b'c',b'd']],'inputs')
        return dict(confirmation=dict(stages=[dict(passes=True)]),verdict=dict(nominee=['m2e',128]))
    with tempfile.TemporaryDirectory() as tmp:
        a,b,c,d=[str(Path(tmp)/k) for k in 'abcd']
        for key,f in zip('abcd',[a,b,c,d]):Path(f).write_bytes(key.encode())
        for stage,extra,target in [('matched',[],c),('drawn',['--matched',c],d)]:
            order=['demo','compiler','reference',stage]
            rest=['--screen',b,*extra,'--device',target]
            expected=order+rest
            with patch.object(sys,'argv',order+['--proof',a]+rest),patch.object(g,'audit',dummy), \
                 patch.object(guard93.run93,'main',wrapper),redirect_stdout(StringIO()):
                guard93.main()
def tests(b,v):
    base=v['base'];chain=v['confirmation'];n=0
    for ix in [0,1]:
        row=chain['stages'][ix]
        for width in p.WIDTHS:
            for tag in p.TAGS:
                q=deepcopy(chain)
                q['stages'][ix]['capacity_blocks'][str(width)][tag]+=1
                n+=t.reject(g.validate,base,q)
        for k in ['stage','screen','previous','confidence_from_file','continuous_verdict','passes']:
            q=deepcopy(chain)
            q['stages'][ix][k]=False if k=='passes' else 'invalid'
            n+=t.reject(g.validate,base,q)
        n+=t.reject(grade93.audit,b[ix+2],row['stage'],row['screen'],tuple(chain['ranked_first']),row['previous'])
    for key,val in [('screen',''),('ranked_first',['m2l',128]),('eligible_long',False),('new_speed_claim',True)]:
        n+=t.reject(g.validate,base,dict(chain,**{key:val}))
    for k in [0,1]:
        o=dict(chain,stages=chain['stages'][:k],eligible_long=False)
        need(g.validate(base,o)['eligible'] is False,'insufficient proof')
    return n
if __name__=='__main__':
    b,v=build()
    if sys.argv[1:]==['--pipe']:
        print(enc(dict(fixture=True,records=[base64.b64encode(k).decode() for k in b],report=v)).decode())
    else:
        need(not sys.argv[1:],'mode')
        arguments()
        n=tests(b,v)
        need(n==66 and v['verdict']['capacities_checked']==72,'links')
        print('Synthetic only, linked records',len(b),'rejected',n)
