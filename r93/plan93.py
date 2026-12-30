"""Bind two specific confirmation procedures to the original eight-arm screen."""
from pathlib import Path
from fractions import Fraction as F
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs93 as d
from inputs93 import HERE,ROOT,STAGES,need,pin,enc,digest
R91='eb5e1503538ebb447914cfff5e1712af300bede14f4d4d1373fd7baed237a626'
R92='9a557026d1193cf7ec933f85ccaa24033902a0dab6272f488cc5b4de3d4503c1'
OLD='6153bf0c76d89e55776332cd6f9533c1012fbd8c3b3b98f2178f666dd4d81fe0'
HELD='fa7f1130c63119508d50ef5f7942ce3e07ba10b54e1e12df6804ce5edc15d68a'
SCREENDIR=ROOT/'r83' if (ROOT/'r83').is_dir() else HERE.parent/'eight83'
CODES={
 'fresh83.py':'9765c7233b97c3df63e5fa001769f2db4e9cef5147ff13204950391a670ce644',
 'inputs83.json':'c74aa7d78d158cd4c48605ad9b024a03fc56ff66e0f0e5417b2f321b735d0739',
 'order83.py':'b0e338e1baf024381557a66f92f65c287a4a66600a616e100b76605cd196779a',
 'plan83.py':'683df62f71fdd96932ed99452105ccb9abba1a1027e6ccaeb401e2fb613230cd',
 'run83.py':'6356631e7e9c640c24b03bffe1aa5f142b86a5cd50cd8c4aaea0f5b3ea5811b7',
 'study83.py':'ed4e7a918d11467d2e63c24a5e15c2737115bdf415eabcee1cc0156604268ea6'}
for f,h in CODES.items():pin(SCREENDIR/f,h)
d.check('r91',R91);d.check('r92',R92)
sys.path[:0]=[str(SCREENDIR),str(ROOT/'r91'),str(ROOT/'r92')]
import plan83 as a,study83 as study,run83 as run
import match91 as m,probe92 as z
from probe92 import TAGS,WIDTHS,TIMES
need(TIMES==tuple(m.CLOCKS) and TAGS==tuple(a.TAGS)==tuple(m.TAGS) and WIDTHS==tuple(a.SIZES),'shared labels')
def data():
    q=json.loads(pin(HERE/'hold93.json',HELD));d.verify(q)
    return q
def identity():
    return {f:digest((HERE/f).read_bytes()) for f in ('inputs93.py','plan93.py','grade93.py','run93.py')}
def rank(summary):
    if summary['timing_usable'] is not True:return []
    values=summary['results']
    def key(entry):
        arm,width=entry
        table=values['timing'][str(width)]
        rel=[]
        for clock in TIMES:
            t=table[clock]['summary']
            rel.extend(F(t[b]['ns'],t[arm]['ns']) for b in TAGS[:2])
        return -min(rel),-F(1,table['wall_ns']['summary'][arm]['ns']),TAGS.index(arm),width
    return sorted(values['candidates'],key=key)
def winner(blob):
    report=study.audit(blob)
    ranks=rank(report)
    need(ranks,'no eligible screen candidate')
    return tuple(ranks[0])
def warm():return list(a.warm())
def scheduled(stage,arm,width,bits):
    yield from warm()
    if stage=='matched':
        need(bits==[],'no random assignments')
        for i,r,rep,j,x in m.positions(TAGS.index(arm),width):
            yield (stage,i+3,width,72*r+24*rep+j,TAGS[x])
    else:
        need(stage=='drawn' and len(bits)==288 and all(type(x) is int and x in (0,1) for x in bits),'draws')
        for bx,(idx,w,slot,pair,prefix) in enumerate(z.blocks(arm,width)):
            for j,t in enumerate(prefix+[pair[bits[bx]]]):yield (stage,idx,w,slot+j,t)
def protocol():
    need(a.manifest()['schema_sha256']==OLD,'baseline plan')
    data()
    designs=json.loads((ROOT/'r91/match91.json').read_bytes())
    probs=json.loads((ROOT/'r92/design92.json').read_bytes())
    need(probs==z.proof() and m.rule()==designs['contrast'],'protocol')
    for conf in designs['designs']:
        arm,w=conf['tag'],conf['nt']
        need(digest(enc(list(m.positions(TAGS.index(arm),w))))==conf['plan'],'schedule')
        for stage,bits in [('matched',[]),('drawn',[0]*288),('drawn',[1]*288)]:
            qs=list(scheduled(stage,arm,w,bits))
            need(len(qs)==2664 and len(set(qs))==len(qs),'labels')
    return dict(original=OLD,screen=CODES,heldout=HELD,r91=R91,r92=R92,physical=d.R86,
       code=identity(),policy=dict(first_only=True,rank_by='worst relative time, wall time, label and block size',
       matched=dict(minimum_ns=650000,common=5,delete=2,positive=True),drawn=probs,
       stages=list(STAGES),blocks=[64,128,256],clocks=list(TIMES)),
       total_per_stage=2664,scored_per_stage=2592,words=2664*4177920,warm=digest(enc(warm())),
       generated_device_data=False)
if __name__=='__main__':
    q=protocol()
    print('Held-out protocol',digest(enc(q)),q['total_per_stage'],q['words'])
