"""Bind the full scale witness, initial comparison and both independent confirmation steps."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs93 as data
from inputs93 import ROOT,need,digest,enc
R83='f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c'
data.check('r83',R83)
sys.path.insert(0,str(ROOT/'r83'))
import link83,plan93 as p,grade93
def validate(base,chain):
    ratings=p.rank(base['screen'])
    need(ratings and chain['ranked_first']==list(ratings[0]),'rank')
    need(chain['screen']==base['screen']['source_sha256'],'screen assignment')
    prev=None
    rows=chain['stages']
    need(len(rows)<=2 and chain['new_speed_claim'] is False,'claim')
    for i,v in enumerate(rows):
        need(v['stage']==p.STAGES[i] and v['screen']==chain['screen'] and v['previous']==prev,'binding')
        if i:need(rows[i-1]['passes'] is True,'matched contrast')
        need(v['confidence_from_file'] is False and v['continuous_verdict'] is None,'scope')
        link83.same(base['matched'],v['capacity_blocks'])
        prev=v['source_sha256']
    eligible=len(rows)==2 and all(v['passes'] is True for v in rows)
    need(chain['eligible_long'] is eligible,'declaration')
    return dict(nominee=chain['ranked_first'],captures=2+len(rows),capacities_checked=24*(1+len(rows)),
        eligible=eligible,long_measurement=None)
def audit(proof,screen,stages):
    base=link83.together(proof,screen)
    chain=grade93.chain(screen,stages)
    return dict(base=base,confirmation=chain,verdict=validate(base,chain))
if __name__=='__main__':
    need(3<=len(sys.argv)<=5,'proof, screen and optional ordered confirmation files')
    a,b,*rest=[Path(v).read_bytes() for v in sys.argv[1:]]
    print(enc(audit(a,b,rest)).decode('ascii'))
