"""An in-memory numerical witness and screen. Export only with explicit fixture marks."""
from pathlib import Path
from copy import deepcopy
import sys,base64,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import link83 as g,test83,test97
from link83 import need,p,m,w,screen,enc,digest
def build(case=1):
    spec=p.schema()
    groups,rows=test83.make(case,spec)
    doc=dict(verified_inputs=18,paired_queries=[],client_checks=[],complete=True,code=p.sources(),
          plan=digest(enc(spec)),host_sizes=dict(EATRW=4096),device_sizes=dict(EATRW=8192),
          availability_bytes=512,rows=rows,groups=groups,samples=[],checkpoints=[],rechecks=[],
          seen=True,final_check=True,after_release=True,**test83.fake_caps())
    now=13250000000
    for r in rows:
        x=now+200000;y=x+r['wall_ns']
        r.update(include_start=now,begin_ns=x,submit_ns=y-r['inside_ns'],end_ns=y,checked_ns=y+4000000,
            words=p.d.WORDS,errors=0,boundaries=True)
        now=y+5000000
    def point(t,force=False):
        ss=doc['samples'];n=len(ss)
        active=force or t-ss[-1]['start_ns']>=205000000
        doc['checkpoints'].append([t,n if active else -1])
        if not active:return
        ss.append(dict(W=100,limit=400,enforced=400,C=40,util=0,clock=1000,flags=0,
            start_ns=t,e0_ns=t+3000,e1_ns=t+4000,sample_ns=t+6000,delta_mJ=(t-1000000000)//10000,
            external=0,compute=0,new_mixed=0,retry_bad=0))
        doc['client_checks'].extend([[n,0],[n,1]])
        doc['paired_queries'].append([n,3,t+500,t+1000,t+1500,t+2000,3,3,3,0])
    for n in range(13):point(1000000000+n*1000000000,True)
    for v in doc['rows']:
        point(v['include_start']+10);point(v['end_ns']+20)
    end=doc['rows'][-1]['checked_ns']
    point(end+100000,True);point(end+250000,True)
    doc['end_ns']=end+300000
    return doc
def export(doc):
    return gzip.compress(enc(dict(doc,fixture=True)),compresslevel=2,mtime=0)
def fixture():
    proof=test97.full();d=build()
    a=w.review_run(proof);b=screen.review_run(d)
    x=export(proof);y=export(d)
    a['source_sha256']=digest(x);b['source_sha256']=digest(y)
    r=dict(witness=a,screen=b,matched=g.map_limits(proof),long_result=None)
    g.same(r['matched'],b['capacity_blocks'])
    need(b['timing_usable'] and b['results']['candidates']==[['m2e',128]],'nomination')
    return proof,d,x,y,r
def reject(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise AssertionError('corrupted linkage')
def main():
    proof,d,x,y,report=fixture()
    if sys.argv[1:]==['--pipe']:
        print(enc(dict(fixture=True,witness=base64.b64encode(x).decode(),screen=base64.b64encode(y).decode(),
                     report=report)).decode())
        return
    need(not sys.argv[1:],'arguments')
    n=reject(w.audit,x)+reject(screen.audit,y)
    limits=report['matched']
    for size in p.SIZES:
        for k in p.TAGS:
            a=deepcopy(limits);a[str(size)][k]+=1
            n+=reject(g.same,limits,a)
    prior=m.schema();spec=p.schema()
    for k in p.TAGS:
        for field in ['grid','nt','reg','image','width']:
            q=deepcopy(spec)
            q['arms'][k][field]=0
            n+=reject(g.map_limits,proof,prior,q)
    for j,(arm,grid,nt) in enumerate(prior['configurations']):
        if arm not in p.TAGS:continue
        before=proof['capacity'][j]
        proof['capacity'][j]=0
        n+=reject(g.map_limits,proof,prior,spec)
        proof['capacity'][j]=before
    # Both records can pass individual capacity constraints despite a mismatch.
    d['capacity']['64']['m2e']=13
    checked=screen.review_run(d)
    need(checked['results']['candidates']==[['m2e',128]],'still nominated')
    n+=reject(g.same,limits,checked['capacity_blocks'])
    need(n==87,'negative tests')
    print('Fixture only, numerical witness',report['witness']['calls'],'screen',len(d['rows']),'rejections',n)
if __name__=='__main__':main()
