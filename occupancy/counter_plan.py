"""CPU-only specification for an optional c8x64 counter control.

No collection code. This independent experiment would need its own approved
observer and complete hardware receipt. A duration or occupancy API result
cannot substitute for an actual same-range counter vector.
"""
from collections import Counter
from hashlib import sha256
from itertools import permutations
from pathlib import Path
import gzip
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from warp_bounds import minimum, need

CODES = 'EATRW'
NAMES = ['sm__cycles_elapsed.sum','sm__cycles_active.sum',
         'sm__inst_executed_pipe_tensor.sum','smsp__warps_eligible.sum',
         'smsp__warps_active.sum']
SHAPES = {0:6,14:6,29:3}
IMAGE = '2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2'
INST = 1020*8*4*2*32768


def contract(root):
    raw = gzip.decompress((root/'r47/schedule.json.gz').read_bytes())
    need(sha256(raw).hexdigest()=='cd410ef51d8cee734c18a72a9c1699d3be28211bd40c1f4433fdc47931ad574d',
         'planning input')
    table = json.loads(raw)
    need(table['chip']=='GB202' and table['device_capture'] is False and
         table['availability_image'] is False, 'host plan only')
    need([table['metrics'][k] for k in CODES]==NAMES,'counter vector')
    plans = table['plans']
    need(plans['range']['rows'][CODES]==[1,1784] and
         plans['pm_sampling']['rows'][CODES]==[3,5224], 'scope')
    info = plans['range']['info']
    need([info[k][:2] for k in CODES] ==
         [['sm','gpc_cycle']]*2+[['sm','instruction']]+[['smsp','gpc_cyclewarp']]*2,'units')
    raw = (root/'r61/host.json').read_bytes()
    need(sha256(raw).hexdigest()=='acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96',
         'CPU source')
    doc = json.loads(raw)
    arm = doc['arms']['c8x64']
    need(doc['device_run'] is False and (arm['image'],arm['nt'],arm['grid'],arm['case']) ==
         (IMAGE,256,1020,[8,64,'0321']) and INST*32768==70_093_866_270_720,'image')
    spec = []
    # The other input visits every permutation in reverse group order.
    orders = list(permutations(SHAPES))
    for i,group in enumerate(orders):
        for index,seq in ((3,group),(4,orders[-1-i])):
            sample = doc['inputs']['samples'][index]
            need(sample['errors']==0 and sample['words']==4177920 and sample['rounds']==32768,'work')
            for position,kib in enumerate(seq):
                spec.append(dict(ordinal=len(spec),index=index,turn=i,position=position,
                    image=IMAGE,grid=1020,threads=256,rounds=32768,shared_bytes=kib*1024,
                    capacity=SHAPES[kib],inputs=sample['input_sha256'],output=sample['output_sha256']))
    return spec


def diagnostic(spec, rows):
    """Arithmetic only. Never infer that the device ran or passed a screen."""
    need(len(spec)==len(rows)==36,'row count')
    summary = []
    for expected,x in zip(spec,rows,strict=True):
        need(json.dumps(x['control'],sort_keys=True)==json.dumps(expected,sort_keys=True),'physical control')
        need(all(type(x[k]) is int for k in ('passes','dropped','words','errors')),
             'integer metadata')
        need(x['metrics']==NAMES and x['mode']=='range' and x['passes']==1 and x['dropped']==0 and
             x['same_launch'] is True and x['availability_checked'] is True,'capture')
        need(x['words']==4177920 and x['errors']==0 and x['canaries'] is True,'readback')
        E,A,T,R,W = x['counts']
        cap = expected['capacity']*8
        need(all(type(v) is int and 0<=v<2**53 for v in (E,A,T,R,W)) and
             E>=A>0 and T==INST and A<=W<=A*cap and R<=W,'counter values')
        d = dict(ordinal=expected['ordinal'],capacity_warps=cap,active_cycles=A,
                 above_24_min=0,above_40_min=0,above_40_ready_at_most_2_min=0)
        if cap==48:
            d.update(above_24_min=minimum(A,W,R,25,48)[0],
                     above_40_min=minimum(A,W,R,41,48)[0],
                     above_40_ready_at_most_2_min=minimum(A,W,R,41,2)[0])
        summary.append(d)
    return dict(arithmetic_only=True,qualification=None,rows=summary)


def test(root):
    from copy import deepcopy
    plan = contract(root)
    cells = Counter((x['index'],x['position'],x['shared_bytes']//1024) for x in plan)
    need(len(cells)==18 and set(cells.values())=={2},'positions')
    for i in (3,4):
        groups = [tuple(x['shared_bytes']//1024 for x in plan if
                        (x['index'],x['turn'])==(i,t)) for t in range(6)]
        need(set(groups)==set(permutations(SHAPES)),'permutations')
    # Invented values for unit tests only, never serialized as measurements.
    rows = [dict(control=q,metrics=NAMES,mode='range',passes=1,dropped=0,
            availability_checked=True,same_launch=True,words=4177920,errors=0,canaries=True,
            counts=[110,100,INST,100,2400 if q['capacity']==3 else 4800]) for q in plan]
    s = diagnostic(plan,rows)
    need(s['qualification'] is None and Counter(x['above_40_ready_at_most_2_min']
         for x in s['rows']) == Counter({67:24,0:12}),'synthetic bounds')
    bad = [dict(passes=True),dict(errors=False),dict(mode='pm_sampling'),dict(passes=2),dict(dropped=1),dict(metrics=NAMES[::-1]),
           dict(same_launch=False),dict(availability_checked=False),dict(words=4177919),
           dict(errors=1),dict(canaries=False),dict(counts=[110,100,INST-1,100,2400]),
           dict(counts=[110,100,INST,100,2401]),dict(counts=[110,100,INST,100,2400.0]),
           dict(control=dict(plan[2],shared_bytes=0)),dict(control=dict(plan[2],grid=510)),
           dict(control=dict(plan[2],image='changed'))]
    for change in bad:
        trial = deepcopy(rows)
        trial[2].update(change)
        try:
            diagnostic(plan,trial)
        except ValueError:
            continue
        raise AssertionError('unexpected success')
    print('Host plan only. 36 positions, 17 rejected synthetic cases. No device execution.')


if __name__=='__main__':
    need(len(sys.argv)==2,'python -I -B counter_plan.py RELEASE')
    test(Path(sys.argv[1]).resolve())
