"""Recheck the four real CPU-only rehearsals against the sealed deck manifests."""
from pathlib import Path
import gzip,json,sys,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit120 as a
from audit120 import f,HERE,sha,enc,need
def validate(d,key,records):
    fields={'rehearsal','checked_bytes','checked_words','extra_ops','total_ns','consume_ns','transfers','hardware'}
    need(set(d)==fields and d['hardware'] is False and d['extra_ops']==0,'host only')
    samples=d['rehearsal'];v=summary(samples,key,records)
    need(enc(v)==enc(d),'rehearsal accounting')
def summary(samples,key,records):
    need(len(samples)==4,'cases')
    verdict=[a.check(d,records,None,key,{}) for d in samples]
    need([v['prefix']['label'] for v in verdict]==['tap0','tap1','tap3','tap6'],'order')
    need(len(set(v['record'] for v in verdict))==1 and all(v['kind']=='host' and v['mode']=='rehearsal'
         and v['joint'] is None and v['qualified'] is None and v['shots']==64 for v in verdict),'scope')
    return dict(rehearsal=samples,total_ns=[v['ns'] for v in verdict],
        consume_ns=[v['prefix']['check_ns'] for v in verdict],
        checked_bytes=sum(v['prefix']['checked_bytes'] for v in verdict),
        transfers=sum(v['prefix']['copies'] for v in verdict),extra_ops=0,
        checked_words=sum(v['words'] for v in verdict),hardware=False)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('a',type=Path);ap.add_argument('b',type=Path)
    ap.add_argument('--write',type=Path,nargs=4)
    args=ap.parse_args()
    key=a.load();plans,raw=f.load_decks([args.a,args.b])
    records=f.assemble(plans,raw,'rehearsal')[2]
    path=HERE/'host120.json'
    if args.write:
        items=[json.loads(gzip.decompress(p.read_bytes())) for p in args.write]
        d=summary(items,key,records)
        with path.open('xb') as file:file.write(enc(d)+b'\n')
    doc=json.loads(path.read_bytes())
    need(enc(doc)+b'\n'==path.read_bytes(),'canonical data')
    validate(doc,key,records)
    print('R120 CPU results',doc['checked_bytes'],doc['checked_words'],doc['transfers'],sha(path.read_bytes()))
if __name__=='__main__':main()
