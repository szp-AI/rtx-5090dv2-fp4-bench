"""Map the existing R106 carry commands to explicit, serial CUDA graphs."""
from pathlib import Path
from hashlib import sha256
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import graph136 as driver
from graph136 import need
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r131').is_dir() else HERE.parent/'release'
LOCKS={'131':'47f418becbb0a30174889ba93202e5a1e488eb8ace916cd39eada768d4fd4c42','135':'cc327005bf52a3b82e3b1b2ad7b42275cbe8243cf1f443a44678de355cff2db0'}
def sha(b):return sha256(b).hexdigest()
def pin():
    for k,h in LOCKS.items():
        folder=ROOT/('r'+k);m=folder/'SHA256SUMS'
        need(not folder.is_symlink() and not m.is_symlink() and sha(m.read_bytes())==h,'parent')
        for s in m.read_text('ascii').splitlines():
            val,n=s.split('  ')
            need(n==Path(n).name and not (folder/n).is_symlink() and sha((folder/n).read_bytes())==val,'source')
pin()
sys.path[:0]=[str(ROOT/('r'+i)) for i in LOCKS]
import parents131 as joint,mask135
from parents131 import a,b,enc
p=a.s.p
need(joint.ROOT==ROOT and mask135.ROOT==ROOT and p.HERE==joint.P[106] and a.p is a.proof.plan,'roots')
LENGTHS=(1,16,24,31,32,64)
DIRECT=tuple('c'+str(n) for n in LENGTHS)
GRAPHS=tuple('g'+str(n) for n in LENGTHS)
CONTROLS=('q0','xv32O3')
def tag(t):
    need(t in DIRECT+GRAPHS+CONTROLS,'arm')
    return 'c'+t[1:] if t in GRAPHS else t
def sequence(i,t):
    need(type(i) is int and 0<=i<9,'profile input')
    return p.sequence(i,tag(t))
def args(i,t,pointers):
    import ctypes as c
    need(t in GRAPHS and len(pointers)==3 and all(type(x) is c.c_size_t for x in pointers),'graph addresses')
    out=[]
    for nums in sequence(i,t):
        vals=list(pointers)+[c.c_uint(v) for v in nums]
        raw=(c.c_void_p*len(vals))(*(c.addressof(v) for v in vals))
        out.append((vals,raw))
    return out
def describe():
    pin()
    joint.check()
    spec=p.schema();marker=mask135.validate()
    need(tuple(p.VECTORS)==DIRECT and tuple(p.BASE)==CONTROLS and marker['primary']==123,'names')
    arm=spec['arms']['carry']
    need(arm['grid']==510 and arm['nt']==128,'carry geometry')
    cases=[]
    for i in range(9):
        for t in GRAPHS:
            steps=sequence(i,t)
            n=int(t[1:]) if i else 1
            need(len(steps)==n and steps==sequence(i,tag(t)),'device command count')
            rounds=sum(x[0] for x in steps)
            need(rounds==(32768 if i else 1),'round total')
            instructions=510*4*16*2*rounds
            ops=instructions*32768
            if i:need(instructions==spec['instructions'] and ops==spec['ops'],'same accounting')
            cases.append(dict(index=i,direct=tag(t),graph=t,sequence=steps,nodes=n,edges=n-1,
                              tensor_instructions=instructions,logical_ops=ops,output=spec['outputs'][i]))
    return dict(locks=LOCKS,series=sha(enc(spec)),host_only=True,measured_TOPS=None,
                primary=marker['primary'],module=arm['image'],grid=510,threads=128,words=spec['words'],
                graphs=len(cases),nodes=sum(r['nodes'] for r in cases),edges=sum(r['edges'] for r in cases),
                layouts=6,cases=cases)
def verify():
    doc=describe()
    need(enc(doc)+b'\n'==(HERE/'chains136.json').read_bytes(),'launch manifest')
    return doc
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    if sys.argv[1]=='--write':
        with (HERE/'chains136.json').open('xb') as f:f.write(enc(describe())+b'\n')
    q=verify()
    print('CPU plan',q['graphs'],q['nodes'],q['edges'])
