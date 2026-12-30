"""Frozen FP4 inputs and offline compilation. Does not load any kernels."""
from pathlib import Path
import sys,re,os,ctypes as ct
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'six_pilot.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
from stream_protocol import need,read,encode,save,sha,WORDS
import six_deck as old,mosaic6 as mosaic,scale_trace as trace,fp4_choices as tools
WIDTH=old.WIDTH
TYPES=('q0','p','u','c','m')
CASES={'u':'u64d1s0o031425','c':'block64d1r1o012345','m':'block64d1r1o031425'}
INFILE=HERE/'mosaic_inputs.json'
def label(k,w):return k if k=='q0' else k+str(w)
TAGS=tuple(dict.fromkeys(label(k,w) for w in WIDTH for k in TYPES))

def definitions():
    arms={k:g for k,g in old.definitions().items() if k in TAGS}
    table=mosaic.current()['rows']
    for k,key in CASES.items():
        row=table[key]
        need(row['reg']==62 and len(row['paths'])==3 and
             all(a['instructions']==389+int(k=='u') and a['sync']==int(k=='u') and
                 a['move']==0 and a['gaps']==[6,6] for a in row['paths']),'body')
        for nt in WIDTH:
            arms[label(k,nt)]=dict(grid=174080//nt,nt=nt,**{j:row[j] for j in ('source','reg','image','text')})
    need(set(arms)==set(TAGS) and len(arms)==17 and len({g['image'] for g in arms.values()})==5,'image sets')
    for k,g in arms.items():
        need(g['nt'] in WIDTH and g['grid']%170==0 and
             g['nt']*g['grid']*(16 if k=='q0' else 6)==32*32640,'work')
    return arms

def compile_all(release,nv):
    arms=definitions()
    images={k:v for k,v in old.compile_all(release,nv).items() if k in arms}
    screen,_=mosaic.engine.bind(release)
    run=screen.setup(nv)
    units={k:s for k,s,u,d in mosaic.variants() if d and u==64}
    prior=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)):
            lib=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for k,key in CASES.items():
                src=units[key]
                rec={}
                code,log=run(lib,src,'-O3',record=rec)
                g=arms[label(k,64)]
                need(sha(code)==rec['cubin_sha256']==g['image'] and
                     sha(src.encode('ascii'))==rec['unit_sha256']==g['source'] and
                     sha(tools.code_section(code))==g['text'],'machine code')
                for m,n in [('registers',62),('bytes stack frame',0),('bytes spill loads',0),('bytes spill stores',0)]:
                    need(int(re.search(r'(\d+) '+m,log)[1])==n,'resources')
                for nt in WIDTH:images[label(k,nt)]=code
    finally:os.environ['PATH']=prior
    need(set(images)==set(arms) and all(sha(images[k])==g['image'] for k,g in arms.items()),'rebuild')
    return images

def scaled():
    """Closed form checked against the independent K32 sparse expansion and dot products."""
    import numpy as np
    p=np.arange(510)[:,None];c=np.arange(64)[None,:]
    base=np.array([32,16,-32,-16],'<f4')[(p//4+c//2)%4]
    cases=read(ROOT/'scale_trace.json')['cases']
    need(len(cases)==20,'physical cases')
    for i,row in enumerate(cases):
        r,j=divmod(i,5)
        need((r,j)==(row['rot'],row['coord']),'scale test')
        x,d=trace.inputs(r,j)
        offset=8*((p+c+c//8+r)%4)
        shifts=((d[:,8,None]>>offset)&255).astype('i4')-127
        y=np.ldexp(base,15+2*shifts)[:,None,:].repeat(128,axis=1)
        y.flags.writeable=False
        expected=[row['hashes'][k] for k in (0,1,4)]
        need([sha(t) for t in [x,d,y]]==expected and y.dtype==np.dtype('<f4') and
             np.isfinite(y).all() and (y!=0).all() and not (y.view('<u4')==0x96969696).any() and
             all(t.flags.c_contiguous and not t.flags.writeable for t in (x,d,y)),'reference')
        yield ((x,d),y,32768)

def verify(deck):
    need(set(deck)=={'seeds','ownership','samples','device_run'} and deck['device_run'] is False,'reference only')
    seeds=deck['seeds']
    need(len(seeds)==len(set(seeds))==len(deck['samples'])==7 and
        all(type(s) is str and str(int(s))==s and 2**63<=int(s)<2**64 for s in seeds),'seeds')
    unique=set()
    for i,row in enumerate(deck['samples']):
        need(row['words']==WORDS and row['rounds']==(1 if i==0 else 32768) and
            row['errors']==0 and len(row['input_sha256'])==2,'layout and full samples')
        for h in [*row['input_sha256'],row['output_sha256']]:
            need(re.fullmatch('[a-f0-9]{64}',h) and h not in unique,'reference digests')
            unique.add(h)
    return sha(encode(deck))

def prepare(release,reference,new=False):
    tools.setup(release)
    import verify510
    previous=[*read(ROOT/'fp4_inputs.json').values(),*read(ROOT/'twelve_inputs.json').values(),
              read(ROOT/'six_deck.json'),read(release/'r61'/'host.json')['inputs']]
    prior={v for item in previous for v in item['seeds']}
    for name in ('oracle.json','ref510.json'):
        prior.update(read(release/'r60'/name)['seeds'])
    if new:
        need(not INFILE.exists(),'existing inputs')
        seeds=verify510.plan(6)
    else:
        frozen=read(INFILE)
        verify(frozen)
        seeds=frozen['seeds']
    need(not set(seeds)&prior,'prior input')
    deck,frames=verify510.prepare(reference,seeds)
    verify(deck)
    outputs={v['output_sha256'] for d in previous for v in d['samples']}
    for row,((a,b),y,n) in zip(deck['samples'],frames,strict=True):
        need(not any(t.flags.writeable for t in (a,b,y)) and [sha(a),sha(b)]==row['input_sha256'] and
            y.nbytes==4*WORDS and sha(y)==row['output_sha256'] not in outputs and row['rounds']==n,'checked inputs')
    frames.extend(scaled())
    need(len(frames)==27,'deployment inputs')
    if new:save(INFILE,deck,False)
    need(encode(read(INFILE))==encode(deck),'unchanged')
    return frames

if __name__=='__main__':
    need(len(sys.argv)==5 and sys.argv[1] in ('--freeze','--host'),'mode')
    release,tools_dir,refs=(Path(p).resolve(strict=True) for p in sys.argv[2:])
    images=compile_all(release,tools_dir)
    data=prepare(release,refs,sys.argv[1]=='--freeze')
    print('CPU only',len(data)*WORDS,'reference words,',len(set(map(sha,images.values()))),'images',
          len(images),'geometries',verify(read(INFILE)))
