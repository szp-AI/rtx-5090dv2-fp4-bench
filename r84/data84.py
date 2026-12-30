"""Regenerate the public synthetic workload. Optional cache has only expected results."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from matrix84 import need,enc,sha,make,pack,prepare,digest,HERE,np
CASES=[(238672955,1),(71245361,17),(1892069471,512),(3146124077,512),(397801451,512),
       (2905328329,512),(920318381,512),(3163240091,512),(824726743,512)]
def file(i):
    need(0<=i<9,'case')
    return 'output%02d.u32'%i
def record(folder,index):
    path=folder/('case%02d.json'%index)
    target=folder/file(index)
    seed,steps=CASES[index]
    if not path.exists():
        note,(_,_,z)=prepare(seed,steps,True,True)
        if not target.exists():
            with target.open('xb') as f:f.write(memoryview(z).cast('B'))
        need(digest(target.read_bytes())==note['buffer'][2],'output file')
        with path.open('xb') as f:f.write(enc(note)+b'\n')
    q=json.loads(path.read_bytes())
    need(q['seed']==str(seed) and q['steps']==steps and digest(target.read_bytes())==q['buffer'][2],'resume')
    print('checked',index,steps,q['matrix_prefixes'],q['history_updates'],flush=True)
    return q
def manifest(rows):
    need(len(rows)==9 and len({q['buffer'][2] for q in rows})==9,'cases')
    return dict(cases=rows,inputs=len(rows),matrix_prefixes=sum(q['matrix_prefixes'] for q in rows),
        history_updates=sum(q['history_updates'] for q in rows),packed=sum(q['checked_bytes'] for q in rows),
        output_words=sum(q['words'] for q in rows),device=False)
def save(folder):
    folder.mkdir(exist_ok=True)
    need(folder.is_dir() and not folder.is_symlink(),'folder')
    doc=manifest([record(folder,i) for i in range(9)])
    return doc
def check(folder):
    doc=json.loads((HERE/'cases84.json').read_bytes())
    need(doc==manifest(doc['cases']),'volume')
    for i,(seed,k) in enumerate(CASES):
        ref=doc['cases'][i]
        a,b=make(seed,k)
        x,y=pack(a,b)
        f=folder/file(i)
        need(f.is_file() and not f.is_symlink() and f.stat().st_size==30638080,'length')
        z=np.fromfile(f,dtype='<u4').reshape(170,45056)
        need((seed,k)==(int(ref['seed']),ref['steps']) and [sha(v) for v in (a,b)]==ref['unpacked']
            and [sha(v) for v in (x,y,z)]==ref['buffer'],'data')
        for v in [x,y,z]:v.flags.writeable=False
        yield (x,y,z,k)
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==3,'mode folder')
    mode=sys.argv[1];folder=Path(sys.argv[2])
    if mode=='--create':
        result=save(folder)
        out=HERE/'cases84.json'
        raw=enc(result)+b'\n'
        if not out.exists():
            with out.open('xb') as f:f.write(raw)
        need(out.read_bytes()==raw,'frozen inputs')
        print('verified',digest(raw),{k:v for k,v in result.items() if k!='cases'})
    elif mode=='--check':print('regenerated',sum(1 for q in check(folder)))
    else:raise ValueError('mode')
