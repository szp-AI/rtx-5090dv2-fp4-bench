"""Paired comparison using the archived R41 Or4x1s0O1 and original R37 q0."""
from k780_build36 import *
import hashlib
TAG='Or4x1s0O1'
PAIR=('q0',TAG)
def or4_compile(args):
    q0=compile36(args)['q0']
    src=(BASE/(TAG+'.cu')).read_bytes()
    ref=json.loads((BASE/(TAG+'.json')).read_bytes())
    check(digest(src)==ref['src']=='c6a416dd5f950858c1082a4149c350319646151423c3f875c9da75188126a3b6','Or4 source')
    check(ref['cubin']=='6ee2a9d3573eda757ad2d01a3c148b1b690f45ae8cef15c7e3ec102a1723f649','Or4 pinned CUBIN')
    root=args.nvrtc.resolve().parent
    with os.add_dll_directory(str(root)),tempfile.TemporaryDirectory() as temp:
        m={}
        cub,log=d.base.compile_only(issue.tools(args),src.decode('ascii'),'-O1',record=m)
        size=lambda k:int(re.search(r'(\d+) '+k,log)[1])
        m.update(entry='orbit',nt=128,smem=0,kind='fp',registers=size('registers'),
                 loads=size('bytes spill loads'),stores=size('bytes spill stores'),
                 stack=size('bytes stack frame'),text_sha256=digest(textbytes(cub,'orbit')))
        m['sites']=dict(Counter(i.split()[0].split('.')[0] for i in issue.sass(args,cub,temp)))
        check(m['unit_sha256']==ref['src'] and m['ptx_sha256']==ref['ptx'] and
              m['cubin_sha256']==ref['cubin'] and m['text_sha256']==ref['text'] and
              m['registers']==ref['regs']==108 and m['loads']==m['stores']==m['stack']==0,'Or4 image')
        check(m['cubin_sha256']!=q0[1]['cubin_sha256'] and m['sites'].get('OMMA',0)>=256 and
              not m['sites'].get('QMMA',0),'Or4 operation')
    print('PINNED',TAG,m['cubin_sha256'],m['sites']['OMMA'],m['registers'],flush=True)
    return {'q0':q0,TAG:(cub,m)}

def pair_plan():
    seeds=fresh(14)
    rng=random.Random(wire.bind([str(x) for x in seeds]))
    orders=[list(PAIR),list(PAIR[::-1])]*6
    rng.shuffle(orders)
    orders=[[p,p[::-1]] for p in orders]
    cases=[fixture(seed) for seed in seeds]
    layout=fixture()
    rel=[c[0][1]['wire36'] for c in cases]
    check(len({x['binding_sha256'] for x in rel})==14,'unique inputs')
    return dict(seeds=list(map(str,seeds)),orders=orders,steady=[list(PAIR),list(PAIR[::-1])],
                layout=layout[0][1]['wire36'],bindings=rel),layout,cases

def or_work(t,n):
    check(t in PAIR,'unexpected arm')
    return q.totals('q0',n)

if __name__=='__main__':
    a=r.parse(__doc__)
    check(not a.device,'compile only')
    or4_compile(a)
