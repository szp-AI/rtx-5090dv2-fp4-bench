"""Frozen parent material. A new receiver, extra proof epoch and local binding are recorded separately."""
from pathlib import Path
import sys,hashlib,json,os
from contextlib import ExitStack
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r117').is_dir() else HERE.parent/'release'
LOCKS={"105":"be76af7c93e6e4bba76a3cd30b518bdadbaee3e691b4099ab8a06f0902937de2","106":"eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8","113":"9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a","115":"36324962df60c8fc9571820bc4e73b9a1b818bb8c77fa7c6e34c78634a3b35b1","116":"89b539f8bbcc0a4bbaa9142132087bd8c005442338bb57ceb1e9c2dde074fc8a","117":"ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63"}
def need(x,s):
    if not x:raise ValueError(s)
def digest(b):return hashlib.sha256(b).hexdigest()
def pin(n):
    d=ROOT/('r'+str(n));f=d/'SHA256SUMS'
    need(not d.is_symlink() and not f.is_symlink() and digest(f.read_bytes())==LOCKS[str(n)],'parent seal')
    expected={}
    for v in f.read_text(encoding='ascii').splitlines():
        h,k=v.split('  ')
        need(k not in expected and Path(k).name==k and not (d/k).is_symlink() and digest((d/k).read_bytes())==h,'parent file')
        expected[k]=h
    return expected
def folder(number,private):
    root=HERE.parent/private
    if not root.is_dir():return ROOT/('r'+str(number))
    expected={k:v for k,v in pin(number).items() if k.endswith('.py')}
    need(not root.is_symlink() and set(v.name for v in root.glob('*.py'))==set(expected),'source set')
    for k,v in expected.items():
        need(not (root/k).is_symlink() and digest((root/k).read_bytes())==v,'private source mismatch')
    return root
for n in LOCKS:pin(n)
A=folder(106,'chain106')
B=folder(113,'return113')
sys.path[:0]=[str(A),str(B),str(ROOT/'r116'),str(ROOT/'r117')]
import run106 as s,run113 as t,probe116 as aux,epoch117 as guard,bind117
from run106 import proof105 as proof,verify105,plans,helper,suitectx
from proof105 import plan as p
from plan105 import enc,WORDS
need(s.p.HERE==A and t.p.HERE==B and s.proof105 is t.proof105 and
    p.HERE==ROOT/'r105' and aux.HERE==ROOT/'r116' and bind117.HERE==ROOT/'r117','parent roots')
def screens():
    return {106:(s,s.study106),113:(t,t.study113)}
def proof_inputs():
    q=p.schema()
    original=proof.inputs_for(q)
    extra=aux.frozen()
    expanded=aux.extend(original,extra)
    need(len(original[0])==44 and len(expanded[0])==len(expanded[1])==72,'input count')
    return q,original,extra,expanded
def prepare_paths(a):
    inputs_105=proof_inputs()
    q,orig,extra,v=inputs_105
    for k in ('compiler','reference','cupti','range_file'):
        setattr(a,k,getattr(a,k).resolve(strict=True))
    x=s.p.schema();y=t.p.schema()
    need(q['arms']==x['arms']==y['arms'] and x['outputs']==y['outputs'],'matching programs')
    images,inputs,quiet,eng=s.prepare(a.compiler,a.reference,x)
    need(set(images)==set(q['arms']) and all(digest(image)==q['arms'][k]['image'] for k,image in images.items()),'images')
    need([digest(memoryview(z)) for _,z,_ in inputs]==x['outputs'],'results')
    return dict(images=images,inputs=inputs,quiet=quiet,eng=eng,proofs=inputs_105,profiles={106:x,113:y})
def profiler(a,es):
    m=helper(a.range_file)
    api=suitectx(es,m,a.cupti)
    sizes=plans(m,api,None)
    return m,api,sizes
