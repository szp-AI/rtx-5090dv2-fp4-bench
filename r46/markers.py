"""Recover anonymous 32 ns marker grids. No device, decompression tools or non-standard packages."""
from pathlib import Path
from itertools import accumulate
from importlib.util import spec_from_file_location,module_from_spec
import hashlib,json,gzip,re
root=Path(__file__).resolve().parent
mat=root/'matrices'
old=root.parent/'r38'
prior=root.parent/'r42'
summary=old/'DV2-Frontier'/'partition01.json.gz'
offsets=prior/'offsets.json.gz'
wave=old/'g1'
def need(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def compact(x):return json.dumps(x,separators=(',',':'),allow_nan=False).encode()
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def checked_source(p,h):
    need(not p.is_symlink() and sha(p.read_bytes())==h,'source '+p.name)
def reference(script,h):
    checked_source(script,h)
    s=spec_from_file_location(script.stem,script)
    mod=module_from_spec(s)
    s.loader.exec_module(mod)
    return mod
def manifest():
    seen=set()
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,name=line.split('  ')
        need(re.fullmatch(r'(matrices/)?[a-zA-Z0-9._-]+',name) and name not in seen,'duplicate or path')
        p=root/name
        need(p.resolve().is_relative_to(root),'scope')
        checked_source(p,h)
        seen.add(name)
    expected={'markers.py','audit_grid.py','test_grid.py','independent.cjs','README.md','LICENSE','.gitattributes','analysis.json.gz'}
    expected|={'matrices/'+f.name for f in mat.iterdir() if f.is_file()}
    need(seen==expected,'manifest coverage')
def open_run():
    checked_source(summary,'85c5ca446c295c401d6139df69dad55f7d652fbdbf8d9bba4c3e58d4e852c60b')
    checked_source(offsets,'370b242bb5e3ace2a88ce2360f33d8c4839dfba460da5261ae150df2b1a1e7a7')
    checked_source(mat/'index.json','40503e9c38ebb253afbb15c17ac5d4706da7cfb99bf89ca50f3073e6d1e73a0b')
    doc=load(summary)
    plan={(a,s,b,f) for a in ('int8','fp4') for s in (748731,297208) for b in (1,2,4,8)
          for f in ('small','forward','reverse','observed')}
    need(doc['complete'] is True and len(doc['runs'])==64 and
         {(x['kind'],x['seed'],x['requested'],x['phase']) for x in doc['runs']}==plan,'plan')
    return doc,json.loads((mat/'index.json').read_bytes())
def check_part(x,run,start,expected):
    need(isinstance(x,dict) and set(x)=={'run','first','data'} and type(x['run']) is type(x['first']) is int
         and x['run']==run and x['first']==start,'segment')
    need(isinstance(x['data'],list) and 0<len(x['data'])<=170-start,'segment size')
    out=[]
    for seq in x['data']:
        need(isinstance(seq,list) and len(seq)==8,'warp count')
        group=[]
        for v in seq:
            need(isinstance(v,list) and len(v)==expected,'width')
            need(all(type(q) is int and 0<=q<2**24 for q in v) and 0 not in v[1:],'deltas')
            group.append([32*q for q in accumulate(v)])
        need(max(u[0] for u in group)<min(u[-1] for u in group),'shared span')
        out.append(group)
    return out
def expand(rows,index,directory=mat):
    need(len(index)==len(rows)==64,'index length')
    seen=set()
    want={}
    for k,idx in enumerate(index):
        need(set(idx)=={'run','parts','sha256'} and type(idx['run']) is int and idx['run']==k and
             isinstance(idx['parts'],list) and 1<=len(idx['parts'])<=5,'index')
        for name in idx['parts']:
            need(isinstance(name,str) and re.fullmatch(r'(observed-\d\d-\d|controls-\d\d)\.json\.gz',name)
                 and (name.startswith('observed')==(rows[k]['phase']=='observed')),'file')
            want.setdefault(name,[]).append(k)
    need(set(want)|{'index.json'}=={p.name for p in directory.iterdir()},'file set')
    cache={}
    for name,indices in want.items():
        path=directory/name
        need(not path.is_symlink() and path.stat().st_size<60000,'file size')
        data=load(path)
        need(len(indices)==len(set(indices)) and [t['run'] for t in data]==indices,'part order')
        for x in data:cache[(name,x['run'])]=x
    for k,(r,idx) in enumerate(zip(rows,index)):
        need(not {'ids','markers_ns'}&r.keys(),'already expanded')
        grid=[]
        for name in idx['parts']:
            grid+=check_part(cache.pop((name,k)),k,len(grid),129 if r['phase']=='observed' else 2)
        need(len(grid)==170 and min(v[0] for g in grid for v in g)==0,'grid span')
        need(sha(compact(grid))==idx['sha256'] and idx['sha256'] not in seen,'matrix hash')
        seen.add(idx['sha256'])
        yield k,r,grid
    need(not cache,'unused row')
def project(row,grid):
    # R42 compares group i with (i+53) mod 170. Our published ring walks
    # that relation in order, so every adjacent pair is an R42 comparison.
    ordered=[None]*170
    for j,g in enumerate(grid):ordered[(j*53)%170]=g
    return dict(row,ids=[i//8 for i in range(1360)],markers_ns=[v for g in ordered for v in g])
def recompute(rows):
    impl=reference(prior/'locality_audit.py','fce91e9630aa8bc3317277b80349b9ed7e8fe171d191fdea7dc6342136928fa9')
    result=impl.replay(dict(complete=True,runs=rows))
    need(compact(result)==compact(load(offsets)),'R42 witnesses and controls')
    return len(result['detail']),sum(len(d['witnesses']) for d in result['detail'])
def profiled():
    impl=reference(wave/'wave_audit.py','b100b6a5aae3ba6e52984a17640db0aa35934df9e8942aaf3a4511a2cc2af065')
    for name,h in [('waves.json.gz','d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c'),
                   ('watch.json','52530da6b4fc55f59cd8b73980476e200282d966a7881e0d38ea01d6f43be3ef')]:
        checked_source(wave/'wave01'/name,h)
    raw,watch=impl.load(wave/'wave01')
    result=impl.replay(raw,watch)
    return raw,result
