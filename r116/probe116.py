"""An additional guarded K32 trial on fresh signed inputs. No speed credit."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import columns116 as c
from columns116 import p,require,enc,digest,WORDS,ROOT,HERE
COL='544c7b1abd6796036843dc129fd9614cd69e22c68ace0f7f20c01d03a8aa8606'
def tagged():
    v=c.validate()
    require(digest(enc(v)+b'\n')==COL,'column anchors')
    out=[]
    for i,job in enumerate(v['walsh']['samples']):
        z=c.tag('walsh',i);(x,m),small,big=z
        require([digest(memoryview(a)) for a in [x,m,small,big]]==job['hashes'],'tagged data')
        out.append(z)
    return out
def plan():
    import numpy as np
    src=c.validate()['walsh']['samples']
    # Independently build sums in integer quarter units from the verified short dot products.
    ref=tagged();tags=p.lab.make_c()
    label=(tags[1]*4).astype('<i4')
    rows=[];units=[]
    for i,((x,m),small,big) in enumerate(ref):
        t=(small.reshape(-1)*2).astype('<i4')
        require(t.max()<=208 and t.min()>=-208 and not (t==0).any(),'units')
        units.append(t)
        for length in (1,32768):
            h=src[i]['hashes'][2+int(length>1)]
            require(digest(memoryview(t.astype('<f4')*np.float32(length/2)))==h,'single')
            for j,k in enumerate(p.MODULES):
                rows.append(['control',44+i,j,k,k,length,'clear',h])
        for sign,name in [(1,'plus'),(-1,'minus')]:
            z=(t*2+sign*label).astype('<f4')*np.float32(.25)
            need_hash=digest(memoryview(z))
            for j,k in enumerate(p.NEW):
                rows.append(['signed',44+i,j,k,k,1,name,need_hash])
    for j,t in enumerate(p.CHAINS):
        a=np.zeros(WORDS,'<i4');done=0
        for k,i,n,resume in p.m.steps(j,t):
            require(bool(resume)==bool(k),'mixed order')
            a+=units[i]*(n*2);done+=2*n
            require(max(-int(a.min()),int(a.max()))<=208*done<2**24,'exact integer')
            h=digest(memoryview(a.astype('<f4')*np.float32(.25)))
            rows.append(['mixed',44+i,k,p.design.function(t),t,n,'keep' if resume else 'clear',h])
        require(done==65536,'panels')
    require(len(rows)==535 and len({enc(r) for r in rows})==535 and WORDS==4177920,'scope')
    return dict(rows=rows,columns=COL,throughput=None,device=False,words=WORDS*len(rows),
                control=224,signed=112,mixed=199,inputs=[v['hashes'][:2] for v in src])
def frozen():
    path=HERE/'probe116.json'
    x=json.loads(path.read_bytes())
    require(x['columns']==COL and len(x['rows'])==535 and enc(x)+b'\n'==path.read_bytes(),'plan')
    return x
def extend(inputs,q):
    upload,ref,labels=inputs
    require(len(upload)==len(ref)==44,'legacy positions')
    extra=tagged()
    require(q['inputs']==[[digest(memoryview(w)) for w in ab] for ab,_,_ in extra],'source anchors')
    return upload+[(ab,long,32768) for ab,short,long in extra],ref+extra,labels
def verify_refs(q):
    import proof105
    x=tagged();refs=[None]*44+x
    labels=p.lab.make_c()
    inputs=(None,refs,labels)
    prior=None
    for row in q['rows']:
        want=proof105.reference(row,inputs,prior)
        require(digest(memoryview(want))==row[-1],'FP32 versus integer')
        prior=want
if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify'],['--replay']),'mode')
    if sys.argv[1]=='--write':
        data=plan()
        with (HERE/'probe116.json').open('xb') as out:out.write(enc(data)+b'\n')
    q=frozen()
    if sys.argv[1]=='--verify':require(plan()==q,'integer reference')
    verify_refs(q)
    print('R116 supplementary host checks',len(q['rows']),q['words'],digest(enc(q)+b'\n'))
