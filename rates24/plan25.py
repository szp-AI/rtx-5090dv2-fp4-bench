"""Static crossed controls at 128 threads. There is no launch function."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
PINS={'order25.json':'a5975f89ce32d72f69173d0c98ce2cd2369768421eb2ff9eb96f1ccdd23b1ccd',
      'flow.json':'48f8c76d220f7e3b4eec402b4f4601f6f27f20ed67d992acbc603ff84e0edad4',
      'design24.py':'b89785ce1690f38865ea3e8a56f2294efddd32c2b86ee7d1d212738aee1e258f'}
LABELS=['rot0','rot4','rot1','rot5','rot2','rot6']


def need(ok,why):
    if not ok:
        raise ValueError(why)


def design(root):
    for key,pin in PINS.items():
        path=(root/'rates24' if key.endswith('.py') else HERE)/key
        need(sha256(path.read_bytes()).hexdigest()==pin,'changed '+key)
    sys.path.insert(0,str(root/'rates24'))
    import design24
    old=design24.choices(root)
    flow=json.loads((HERE/'flow.json').read_bytes())
    order=json.loads((HERE/'order25.json').read_bytes())
    need(flow['device_run'] is order['device_run'] is False and
         flow['qualification'] is order['qualification'] is None,'scope')
    d=order['variants']
    need(d['cols']['image']==old['W4']['image']==flow['images']['baseline']['weave']['image'],
         'original W')
    groups=order['equal_384_position_sequences']
    cols=[['cols','rot1','rot2'],['rot4','rot5','rot6']]
    def match(key,labels):
        need(any(set(labels)<=set(group) for group in groups[key]),'inconsistent '+key)
    for key in ('panel','slot','distance','scale_hint','move'):
        match(key,cols[0]+cols[1])
    for r in cols:
        match('row',r)
    for c in zip(*cols):
        match('column',c)
    arms={'q0':old['q0']}
    for i,tag in enumerate(LABELS):
        k=cols[i%2][i//2]
        x=d[k]
        need(x['scale_reuse_flags']==18 and x['B_reuse_flags']==[2,0,14][i//2]
             and x['adjacent_same_A_B_meta_sa_sb']==[0,[3,0,14][i//2],0,19,19]
             and x['renamed']==45,'factor levels')
        need([z[0] for z in x['fragment_short_count_max']]==
             ([4,12,20] if i%2==0 else [0,8,16]),'affected fragments')
        # rot0 uses the original pinned weave source. cols is identical after compilation.
        src=flow['images']['baseline']['weave'] if tag=='rot0' else x
        arms[tag]=dict(image=x['image'],source=src['source'],grid=340,nt=128,
                       register_only_bound=2,row_level=i%2,column_level=i//2)
    need(len(set(a['image'] for a in arms.values()))==7,'duplicate function')
    mapping=dict(zip(design24.LABELS,LABELS,strict=True),q0='q0')
    plan=[(p,i,s,mapping[tag],n) for p,i,s,tag,n in design24.design(root)]
    for side in (0,1):
        points=[j for j,x in enumerate(plan) if x[0]=='score' and x[1]>=2 and x[2]==side]
        need(Counter(tuple(x[3] for x in plan[j-2:j+1]) for j in points)==
             Counter(product(arms,arms,LABELS)),'predecessors')
        for tag in LABELS:
            main=[j for j in points if plan[j][1]>=3 and plan[j][3]==tag]
            need(len({(j-14)%90 for j in main})==len(main)==42,'positions')
            need(Counter(plan[j][1] for j in main)==Counter(dict.fromkeys(range(3,9),7)),'inputs')
    return plan,dict(device_run=False,qualification=None,arms=arms,inputs=PINS,
                     planned_launches=len(plan),scored=sum(z[0]=='score' for z in plan),
                     planned_main_per_arm_per_direction=42,
                     plan_sha256=sha256(json.dumps(plan,separators=(',',':')).encode()).hexdigest())


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--check',type=Path)
    cli.add_argument('--dump',action='store_true')
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    rows,report=design(a.root.resolve())
    if a.check:
        need(report==json.loads(a.check.read_bytes()),'plan mismatch')
        print('Matched six offline arms and the reference. No device calls.')
    else:
        print(json.dumps(rows if a.dump else report,indent=None if a.dump else 2))
