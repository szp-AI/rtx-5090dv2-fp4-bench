"""Count old bytes that would match if one synchronous read silently omitted them.
Only pinned CPU references are used. This is not an estimate of driver errors.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from hashlib import sha256

HERE=Path(__file__).resolve().parent
W=4_177_920
B=4*W
PINS={
 'occupancy/residency.py':'90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c',
 'rates24/plan25.py':'c92ad2c83695065fd3aa94edb667a7f7df9f32de3b727be68c04438f7fd841e8',
 'rates24/oracle24.py':'4aa6890ba70be1dbf73a927ac818295d353525ab25c1223ef70a0508eafdac62',
 'rates24/plan25.json':'df79eb2e4f73cf1c401009cf0daf07a76a6321185635ef32d0abbb5fe0f95d19'
}


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def setup(root,ref):
    for path,pin in PINS.items():
        need(sha256((root/path).read_bytes()).hexdigest()==pin,path)
    sys.path[:0]=[str(root/'rates24'),str(root/'occupancy')]
    import oracle24,plan25,residency
    manifest=json.loads(oracle24.pinned(root/'r61/host.json',oracle24.HOST))
    bits,q=oracle24.helpers(root,ref)
    doc=manifest['inputs']
    gold=[]
    for i,(seed,receipt) in enumerate(zip(doc['seeds'],doc['samples'],strict=True)):
        args,y=q.ref.witness(int(seed),32768) if i else q.probe(int(seed))
        need(y.nbytes==B and receipt==dict(input_sha256=list(map(bits.sha,args)),
              output_sha256=bits.sha(y),rounds=32768 if i else 1,words=W,errors=0),'fixture')
        gold.append(y.view('u1').reshape(-1))
    need(len(gold)==9 and len(set(bits.sha(z) for z in gold))==9,'unique outputs')
    jobs,summary=plan25.design(root)
    need(summary==json.loads((root/'rates24/plan25.json').read_bytes()),'static order')
    plans={'r61':[[j[1],j[4]] for j in manifest['schedule']],
           'rotations':[[j[1],j[4]] for j in jobs]}
    for name in (residency.ORIGINAL,residency.BALANCED):
        rows,_=residency.trial_plan(name)
        plans[name]=[[j[1],1] for j in rows]
    return gold,plans


def pair(x,y):
    import numpy as np
    eq=(x==y)
    words=np.count_nonzero(x.view('<u4')==y.view('<u4'))
    blocks=np.count_nonzero(eq.reshape(-1,4096).all(axis=1))
    # End a maximal run at each mismatch. Include the prefix and suffix.
    prev=-1
    longest=0
    step=1<<20
    for base in range(0,B,step):
        idx=np.flatnonzero(~eq[base:base+step])
        if idx.size:
            longest=max(longest,base+int(idx[0])-prev-1)
            if idx.size>1:
                longest=max(longest,int(np.diff(idx).max())-1)
            prev=base+int(idx[-1])
    return words,int(eq.sum()),max(longest,B-1-prev),blocks


def audit(gold,plans):
    import numpy as np
    keys=('equal_words','equal_bytes','longest_bytes','equal_blocks')
    result={k:[[0]*9 for _ in gold] for k in keys}
    for i,x in enumerate(gold):
        for j,y in enumerate(gold[:i+1]):
            values=(W,B,B,B//4096) if i==j else pair(x,y)
            for k,v in zip(keys,values):
                table=result[k]
                table[i][j]=table[j][i]=int(v)
    result['fill_bytes']=[int(np.count_nonzero(x==0x96)) for x in gold]
    result['fill_words']=[int(np.count_nonzero(x.view('<u4')==0x96969696)) for x in gold]
    used=np.zeros(256,dtype=bool)
    for x in gold:
        used[np.unique(x)]=True
    result['absent_bytes']=np.flatnonzero(~used).tolist()
    result['plans']={}
    for name,rows in plans.items():
        flat=[i for i,n in rows for _ in range(n)]
        edges=list(zip(flat,flat[1:]))
        result['plans'][name]=dict(batches=len(rows),launches=len(flat),
            repeats=sum(i==j for i,j in edges),
            stale_pass=sum(result['equal_words'][i][j]==W for i,j in edges))
    return result


def run(root,ref):
    gold,plans=setup(root,ref)
    actual=audit(gold,plans)
    with tempfile.TemporaryDirectory() as tmp:
        files=[Path(tmp)/(str(i)+'.bin') for i in range(9)]
        for f,x in zip(files,gold,strict=True):
            x.tofile(f)
        data=json.dumps(dict(reference=list(map(str,files)),plans=plans)).encode()
        other=json.loads(subprocess.check_output(['node',HERE/'fresh_check.cjs'],
                                                 input=data,timeout=120))
        need(other==actual,'byte scan disagreement')
    changed=[(i,j) for i in range(9) for j in range(i)]
    bounds={}
    for k in ('equal_words','equal_bytes','longest_bytes','equal_blocks'):
        v=[actual[k][i][j] for i,j in changed]
        bounds[k]=[min(v),max(v)]
    return dict(device_run=False,qualification=None,words=W,bytes=B,distinct_pairs=len(changed),
                cross_input_range=bounds,model='one omission after a complete prior read',
                reference_set='nine R61 CPU references',**actual)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('ref',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    result=run(a.root.resolve(),a.ref.resolve())
    if a.check:
        need(result==json.loads(a.check.read_bytes()),'unexpected scan')
        print('Matched CPU-only byte maps for nine references and four schedules.')
    else:
        print(json.dumps(result,indent=2))
