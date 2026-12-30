"""A matched H screen. Host compilation and reference generation only."""
from pathlib import Path
import sys,re
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
from stream_protocol import sha,read,save,need,WORDS,OPS,encode
import fp4_choices as tools,six_build as orig,six_scale_build as changed

TRIALS=('h_012345_64','prmt_h_012345_64')
WIDTH=(64,128,256,512)
TAGS=('q0','q0_repeat')+tuple(m+str(w) for w in WIDTH for m in ('h','p'))
INFILE=BASE/'six_deck.json'
def actual(label):return 'q0' if label=='q0_repeat' else label
def named(prefix,family):
    doc=read(BASE/('six_scale.json.gz' if family else 'six_study.json.gz'))
    need(doc['gpu_runs']==0 and doc['work']==OPS and doc['outputs']==WORDS,'original work')
    pick=TRIALS[family]
    stats=dict(zip(doc['columns'],doc['details'][pick],strict=True))
    need([stats[k] for k in ('reg','stack','loads','stores','loop_mma','moves')]==[62,0,0,0,384,1-family]
         and stats['gaps']==([[6,384]] if family else [[4,2],[6,380],[8,2]]),'loop')
    source=(BASE/('six_scale_h.cu' if family else 'six_h.cu')).read_bytes()
    need(sha(source)==stats['source'],'source file')
    return {prefix+str(w):dict(grid=174080//w,nt=w,**{k:stats[k] for k in ('source','image','ptx','reg')}) for w in WIDTH}

def definitions():
    q=read(BASE/'stream_plan.json')['arms']['q0']
    arms=dict(q0={k:q[k] for k in ('grid','nt','source','ptx','image','reg')})
    arms.update(named('h',0));arms.update(named('p',1))
    need(set(arms)==set(map(actual,TAGS)) and len({g['image'] for g in arms.values()})==3,'three programs')
    for tag,g in arms.items():
        need(g['nt'] in WIDTH and g['grid']%170==0 and g['nt']*g['grid']*(16 if tag=='q0' else 6)//32==32640,'tile coverage')
    return arms

def compile_all(release,nv):
    # Rebuild and recheck the two H variants, retaining only these and q0.
    arms=definitions()
    old,*_=tools.setup(release)
    import preflight
    base=preflight.compile_set(nv,old)
    images={'q0':base['q0']}
    for i,key in enumerate(TRIALS):
        item=(changed.plans() if i else orig.cases())[key]
        records,copies=orig.compile_cases(release,nv,{key:item},True,'-O3',changed.transform if i else None)
        src,cubin,_=copies[key]
        rec=records[key]
        need(rec['loop']['mma']==384 and not(rec['stack'] or rec['loads'] or rec['stores']),'code layout')
        for w in WIDTH:
            tag=('p' if i else 'h')+str(w)
            g=arms[tag]
            need(all(g[k]==rec[k] for k in ('reg','source','image','ptx')) and
                 g['source']==sha(src.encode('ascii')) and g['image']==sha(cubin),'image changed')
            images[tag]=cubin
    need(all(sha(images[k])==v['image'] for k,v in arms.items()),'pinned code')
    return images

def verify(deck):
    need(set(deck)=={'seeds','ownership','samples','device_run'} and deck['device_run'] is False,'reference only')
    seeds=deck['seeds']
    need(len(seeds)==len(set(seeds))==len(deck['samples'])==12 and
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
    previous=[*read(BASE/'fp4_inputs.json').values(),*read(BASE/'twelve_inputs.json').values(),
              read(release/'r61'/'host.json')['inputs']]
    prior={v for item in previous for v in item['seeds']}
    for name in ('oracle.json','ref510.json'):
        prior.update(read(release/'r60'/name)['seeds'])
    if new:
        need(not INFILE.exists(),'existing inputs')
        seeds=verify510.plan(11)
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
    if new:save(INFILE,deck,False)
    need(encode(read(INFILE))==encode(deck),'unchanged')
    return frames

if __name__=='__main__':
    need(len(sys.argv)==5 and sys.argv[1] in ('--freeze','--host'),'mode')
    release,tools_dir,refs=(Path(p).resolve(strict=True) for p in sys.argv[2:])
    data=prepare(release,refs,sys.argv[1]=='--freeze')
    images=compile_all(release,tools_dir)
    print('CPU only',len(data)*WORDS,'output words,',len(set(map(sha,images.values()))),'images',
          len(images),'launch geometries',verify(read(INFILE)))
