"""R36. CPU references, fresh matched inputs and three pinned sm_120a images only."""
from r36.s2 import q36 as q, wire36 as wire, policy36 as policy
from k780_build35 import (issue,d,r,check,digest,BASE,os,tempfile,C,textbytes,re,Counter,
                          Path,np,random,json,S,QSEEDS)
import itertools,secrets
D=BASE/'r36'
P=D/'s2'
def read(file):return json.loads((P/file).read_bytes())
SUB=read('source.json')
IM=read('contract36.json')
Q=q.Q
N=q.N
def binding():
    for path,h in SUB['subset'].items():
        check(digest((P/path).read_bytes())==h,'host '+path)
    for path,h in read('s3pins.json').items():
        b=(BASE/path).read_bytes()
        # Git stores LF. S2 pinned the Windows CRLF checkout of k780_device.py.
        canon=b.replace(b'\r\n',b'\n')
        if path=='k780_device.py':canon=canon.replace(b'\n',b'\r\n')
        check(digest(canon)==h,'S3 '+path)
    check(tuple(IM)==Q and policy.PLAN['trial']['arms']==list(Q),'arms')
    for t in Q:check(digest((S/'cu'/(t+'.cu')).read_bytes())==IM[t]['unit_sha256'],t)
    check(not policy.PLAN['q5_gate']['q16_speed_range_required'],'no speed veto')
    return True

def compile36(args):
    binding()
    root=args.nvrtc.resolve().parent
    check(digest((root/'nvrtc-builtins64_132.dll').read_bytes())==
          'b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f','builtins')
    os.environ['PATH']=str(root)+os.pathsep+os.environ['PATH']
    images={}
    with os.add_dll_directory(str(root)),tempfile.TemporaryDirectory() as temp:
        lib=issue.tools(args)
        for t in Q:
            src=(S/'cu'/(t+'.cu')).read_bytes().decode('ascii')
            m={}
            cub,log=d.base.compile_only(lib,src,'-O3',record=m)
            size=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry='orbit',nt=128,smem=0,kind='fp',registers=size('registers'),
                     loads=size('bytes spill loads'),stores=size('bytes spill stores'),
                     stack=size('bytes stack frame'),text_sha256=digest(textbytes(cub,'orbit')))
            check(all(m[k]==v for k,v in IM[t].items()),'build '+t)
            m['sites']=dict(Counter(i.split()[0].split('.')[0] for i in issue.sass(args,cub,temp)))
            print(t,m['cubin_sha256'],m['registers'],m['loads'],m['stores'],
                  [m['sites'].get(k,0) for k in ('OMMA','QMMA')],flush=True)
            images[t]=cub,m
    check(len({m['cubin_sha256'] for _,m in images.values()})==3,'alias')
    return images

def fresh(count,exclude=()):
    values=[secrets.randbits(63)+(1<<63) for _ in range(count)]
    check(len(set(values))==count and not set(values)&set(QSEEDS+list(exclude)),'seed reuse')
    return values

def plan(seeds):
    check(len(seeds)==len(set(seeds))==12 and not set(seeds)&set(QSEEDS),'12 new seeds')
    orders=list(itertools.permutations(Q))*2
    random.Random(wire.bind([str(s) for s in seeds])).shuffle(orders)
    return [[list(p),list(p[::-1])] for p in orders]

def fixture(seed=None):
    xs,gold=q.probe() if seed is None else q.ref.witness(seed,N)
    n=1 if seed is None else N
    host=q.case(xs,gold,n)
    m=host[1]
    wire.verify_record(m['wire36'],m['inputs'],q.sha(gold),n)
    if seed is None:check(m['wire36']==SUB['layout'],'layout binding')
    check(not np.any(gold.view('<u4')==0x96969696),'poison collision')
    return host,gold

def prepare():
    seeds=fresh(14)
    schedule=plan(seeds[:12])
    steady=list(Q)
    random.Random(wire.bind([str(s) for s in seeds[12:]])).shuffle(steady)
    layout=fixture()
    cases=[fixture(s) for s in seeds]
    wires=[v[0][1]['wire36'] for v in cases]
    check(len({v['inputs'][0] for v in wires})==len(seeds),'duplicate input')
    spec=dict(seeds=[str(s) for s in seeds],orders=schedule,steady=[steady,steady[::-1]],
              layout=layout[0][1]['wire36'],bindings=wires)
    return spec,layout,cases

if __name__=='__main__':
    args=r.parse(__doc__)
    check(not args.device,'compile only')
    compile36(args)
    print(q.test()['negative_tests'])
    print('CPU cases OK',len(prepare()[2]))
