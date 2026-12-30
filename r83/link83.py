"""Link the independent scale witness to all 24 candidate and reference configurations."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan83 as p,study83 as screen
from plan83 import ROOT,need,enc,digest
R97='965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb'
p.sealed('r97',R97)
sys.path.insert(0,str(ROOT/'r97'))
import plan97 as m,study97 as w
def map_limits(proof,prior=None,spec=None):
    prior=m.schema() if prior is None else prior
    spec=p.schema() if spec is None else spec
    points={tuple(k):v for k,v in zip(prior['configurations'],proof['capacity'],strict=True)}
    need(len(points)==27,'unique witness configurations')
    rows={};keys=set()
    for size in p.SIZES:
        q={}
        for arm in p.TAGS:
            a=spec['arms'][arm]
            need([a[k] for k in ['grid','nt','reg','image','width']]==prior['identity'][arm],'program')
            grid,threads=p.shape(arm,size)
            k=(arm,grid,threads)
            need(k in points and type(points[k]) is int and 0<grid<=170*points[k],'launch')
            q[arm]=points[k];keys.add(k)
        rows[str(size)]=q
    need(len(keys)==20,'18 candidates and two references')
    return rows
def same(limits,rows):
    need(len(rows)==3 and all(set(a)==set(p.TAGS) for a in rows.values()),'reported shape')
    need(enc(limits)==enc(rows),'witness occupancy changed')
def witness(blob):
    audit=w.audit(blob)
    need(audit['words']==3609722880 and audit['programs']==15 and audit['throughput'] is None,'numerical witness')
    return audit,map_limits(json.loads(gzip.decompress(blob)))
def together(prior,measurement):
    a,limits=witness(prior)
    v=screen.audit(measurement)
    same(limits,v['capacity_blocks'])
    return dict(witness=a,screen=v,matched=limits,long_result=None)
if __name__=='__main__':
    need(len(sys.argv)==3,'witness and screen')
    print(enc(together(*(Path(u).read_bytes() for u in sys.argv[1:]))).decode())
