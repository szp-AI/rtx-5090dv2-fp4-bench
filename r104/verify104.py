"""Pure CPU checks of coverage, ranks, encodings and data dependence."""
from pathlib import Path
import sys,json,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import design104 as d,prefix104 as p,labels104 as l
from design104 import LOGICAL,WORDS,need,digest,HERE,enc
import flow67
IMAGES='33a926b694c39152d4c3497fd96f10789548487ca292825c6ebbb1c62186b5ff'
PLAN='3871948e565fbed1bd629dedcb224f2af42f49c7a964619c08bff0a03a6a3161'
LABELS='d0d6bb613ae1d10f30a6696bd918f42920f10b0e96fb01fca495b8ede364d66a'
PREFIX='83803826f8918886be83bb982f788e88375dcb095a968369622977cdbeb664c6'
def controls():
    def load(k,h):return json.loads(d.fixed(HERE/(k+'104.json'),h))
    a,b,labels=load('design',PLAN),load('images',IMAGES),load('labels',LABELS)
    src=d.source()
    need(a==d.design() and a['logical']==LOGICAL and labels['sizes']==l.sizes(),'plan')
    need(set(b['images'])==set(b['backedges'])==set(src) and b['device_run'] is False,'images')
    for k,v in b['images'].items():
        record=b['backedges'][k]
        need(v['source']==a['sources'][k] and v['reg']==record['trace']['registers'],'source')
        if k!='q0':need(d.fixed(HERE/(k+'104.cu'),v['source'])==src[k].encode('ascii'),'module')
        need(flow67.verify(record['trace'])==record['flow'],'data flow')
        idx=record['inventory']
        if k!='q0':need(idx['encoded_loop']==b['backedges']['scalar']['inventory']['encoded_loop'],'loop')
        width=2 if k=='carry' else 1
        need(idx['words_per_access']==width and len(idx['writes'])*width==64 and
            len(idx['reloads'])*width==(0 if k=='q0' else 64),'reload and store')
    return a,b,labels
def exhaustive():
    # Give every occupied bin an order but no information about positions
    # inside it. Independently locate each rank by direct enumeration.
    tested=0
    for v in itertools.product(range(3),repeat=5):
        if not sum(v):continue
        a=p.First([[8,n] for n in v])
        for r in range(1,sum(v)+1):
            i=next(j for j,k in enumerate(v) if k)
            j=next(j for j in range(len(v)) if sum(v[:j+1])>=r)
            low=0 if r==1 or i==j else 8*(j-i-1)
            high=0 if r==1 else 8*(j-i+1)
            need(a.span(r)==[low,high],'rank interval')
            for t in range(1,44):
                l,h=a.count(t)
                need((low>=t)==(h<r) and (high<=t)==(l>=r),'fixed window')
                tested+=1
    return tested
def reject(f,*a):
    try:f(*a)
    except (ValueError,TypeError,AssertionError):return 1
    raise AssertionError('accepted')
def errors(a,b,labels):
    count=sum(reject(d.chain,n) for n in [-1,0,4097,True,1.0,None])
    count+=sum(reject(p.First,q) for q in [[],[[0,1]],[[1,-1]],[[False,3]],[[1,0]],[[1,1.0]]])
    for rec in b['backedges'].values():
        trace=rec['trace']
        for r in trace['steps']:
            if len(r)!=7:continue
            old=r[4]
            try:r[4]=r[3];count+=reject(flow67.verify,trace)
            finally:r[4]=old
    for tag,v in a['arguments'].items():
        if tag=='q0':continue
        for i,(n,s) in enumerate(v):
            need(n in labels['sizes'][a['functions'][tag]] and s==int(i>0),'tag arguments')
    return count
def main():
    a,b,labels=controls()
    x=json.loads(d.fixed(HERE/'prefix104.json',PREFIX))
    need(p.run()==x and len(x['projected'])==122,'coarse model')
    need(x['strongest_setup_margin']==31 and x['first_possible']==[21]*3 and x['first_conservative']==[23,23,24],'thresholds')
    need(all(r['fixed'][1]['count'][0]>=p.goal(900000) and r['fixed'][2]['count'][1]<p.goal(1000000)
        for r in x['first_windows']),'rank crossing')
    need(sum(len(r['sliding']) for r in x['first_windows'])==1,'all origins')
    need(x['first_windows'][1]['sliding'][0]['min_delay_ns']==8628,'delay')
    print('Tiny rank checks',exhaustive(),'rejections',errors(a,b,labels))
    print('Plans',len(a['tags']),'words',WORDS,'per complete job','labels',labels['reference_words'])
if __name__=='__main__':main()