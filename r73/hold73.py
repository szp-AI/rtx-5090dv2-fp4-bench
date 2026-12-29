"""One of two matched transport holdouts. No changes to power or clocks."""
from pathlib import Path
from time import perf_counter_ns as tick
import argparse,sys,gzip,os,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan73 as p, testbed70 as t,transfer70
from plan73 import need,encode,hexof,HERE,SETS
def main():
    import review73
    q=argparse.ArgumentParser(description=__doc__)
    q.add_argument('host',type=Path)
    q.add_argument('synthetic',type=Path)
    q.add_argument('series',choices=SETS)
    q.add_argument('--compiler',type=Path)
    m=q.add_mutually_exclusive_group(required=True)
    m.add_argument('--device',type=Path);m.add_argument('--rehearse',type=Path)
    arg=q.parse_args()
    use=arg.device is not None
    need(os.name=='nt' and c.sizeof(c.c_void_p)==8 and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows')
    need(use==bool(arg.compiler),'compiler mode')
    dest=t.fresh(arg.device or arg.rehearse)
    h=arg.host.resolve(strict=True)
    p.bind(h/'pre01/expected.bin',arg.synthetic.resolve(strict=True))
    t.checkplan()
    _,Reader,arm,_=t.host_engine(h)
    import engine
    j=SETS.index(arg.series)
    config=p.plans()[j];plan=p.schema()
    eng=engine.Engine(config['nonce'],engine.weights(config['seed']))
    need(engine.negative(eng,engine.Slot())==13,'controls')
    book,_=p.fixture(p.fixture_bytes()[j],j)
    order=plan['groups'][arg.series]
    if use:
        import json,preflight
        arms=json.loads((p.ROOT/'r61/host.json').read_bytes())['arms']
        code=preflight.compile_set(arg.compiler.resolve(strict=True),arms)['q0']
        need(hexof(code)==arm['image']==plan['core'],'kernel')
    doc=dict(kind='device' if use else 'host',series=arg.series,complete=False,segments=[],
        negative=13,fixed=hexof((HERE/'fixed73.json').read_bytes()),sources=p.sources())
    print('PREPARED',doc['series'],doc['kind'],doc['fixed'],flush=True)
    with dest.open('xb') as f:
        try:
            if use:t.supervise(doc,order,arm,code,eng,Reader,book)
            else:
                driver=transfer70.Host(eng);z=tick()
                for item in order[:4]:
                    doc['segments'].append(t.segment(item,driver,eng,Reader,book,None,z))
            doc['complete']=True
            out=review73.check(doc,j,host=not use)
            print('CHECKED',out['checked'],flush=True)
        except BaseException as exc:
            doc['complete']=False;doc['reason']=type(exc).__name__
            raise
        finally:
            f.write(gzip.compress(encode(doc),mtime=0))
            print('FINISHED',doc['complete'],len(doc['segments']),flush=True)
if __name__=='__main__':main()
