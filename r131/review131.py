"""The shorter preparation does not replace any stage, randomized holdout or postflight."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents131 import need,enc,sha,large,split,a,b,gate130,HERE
PRIORITY=(105,116,106,'basis','partial','trial',113)
FILES=('parents131.py','inputs131.py','review131.py','window131.py')
def sources():return {n:sha((HERE/n).read_bytes()) for n in FILES}
def selected(k,z):
    if k not in (106,'trial',113):return False
    cand=z['policy']['results']['candidates']
    need(not cand or z['policy']['timing_usable'] is True,'ineligible candidate')
    return bool(cand)
def check_next(active,done):
    need(active==list(PRIORITY[:len(active)]) and len(done)==len(active) and
         set(done)==set(active),'stage order')
    for k in active[:-1]:need(not selected(k,done[k]),'continued after promotion')
    if active and selected(active[-1],done[active[-1]]):return None
    return PRIORITY[len(active)] if len(active)<len(PRIORITY) else None
def summary(active,done,records):
    need(check_next(active,done) is None and set(records)==set(active),'incomplete decision')
    return dict(source=sources(),order=active,selected_stage=active[-1] if selected(active[-1],done[active[-1]]) else None,
        pairs=[[k,sha(records[k][0]),sha(records[k][1])] for k in active])
def post(base,alternate,binding,scope):
    normal=large.r.files(base)
    done=large.r.audit(base,scope)
    need(set(normal)==set(done),'large stages')
    for k,(raw,meta) in normal.items():
        need(b.paired.gate(raw,meta,large.r.unpack)==done[k]['board'],'joint name counts')
    records=dict(normal)
    if alternate.is_dir():
        extra,results=split.r.audit(alternate,scope)
        need(list(results)==list(split.r.ORDER),'split stages')
        if selected('trial',results['trial']):
            raw,info=gate130.accepted(alternate,binding)
            need(extra['trial'][0]==raw and info['candidates']==results['trial']['policy']['results']['candidates'],'split admission')
        done.update(results);records.update(extra)
    scope.final()
    return summary([k for k in PRIORITY if k in done],done,records)
