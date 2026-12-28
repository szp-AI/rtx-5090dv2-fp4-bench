"""Offline reconstruction of public aggregates, compile choices and target arithmetic."""
from pathlib import Path
import hashlib,json,sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import snapshot,k780_compile as k,prl_dist
from snapshot import need
def verify():
    q=json.loads((base/'snapshot.json').read_bytes())
    snapshot.verify(q)
    d=json.loads((base/'k780_build.json').read_bytes())
    arms=d['arms'];variants=k.spec()
    need(set(arms)=={name+suffix for name in variants for suffix in ('','_check')},'images')
    found={};unique=[]
    for name,v in variants.items():
        for suffix in ('','_check'):
            label=name+suffix;m=arms[label]
            need((tuple(m['args']) if m['args'] else None)==v,'knob')
            need(m['registers']==255 and m['smem']==96272 and m['sites']['IMMA']==480,'code geometry')
            origin=found.setdefault(m['text_sha256'],label)
            need(m['same_code_as']==origin,'duplicate')
            if not suffix and label==origin and not (m['stores'] or m['loads'] or m['stack']):unique.append(name)
    need(len(unique)==9 and unique==d['eligible'] and 'fold28' in unique and arms['u6']['same_code_as']=='old','eligible')
    need(arms['old']['text_sha256']=='3550cc679c4593494ca364e3ca521a699ed75d4f25b1344a0dbfb649432b5763','R39')
    unit=2097152*2**32
    req=400*10**12*86400
    shares=(req+unit-1)//unit
    L=510*128*64*32768*2*128*2
    launches=(3352*10**12*1800+L-1)//L
    need((shares-1)*unit<req<=shares*unit and shares==3837,'share arithmetic')
    need(L==70093866270720 and launches==86079,'work arithmetic')
    return dict(measurements={k:q[k]['limit400'] for k in ('dv2','std')},
        eligible=unique,minimum_local_receipts=shares,sparse_logical_ops_per_launch=L,
        launches_at_exactly_1800s=launches)
def manifest():
    f=base/'SHA256SUMS'
    entries={}
    for line in f.read_text('ascii').splitlines():
        dig,name=line.split('  ',1);p=(base/name).resolve()
        need(base in p.parents and not (base/name).is_symlink() and name not in entries,'path')
        need(hashlib.sha256(p.read_bytes()).hexdigest()==dig,'changed '+name)
        entries[name]=dig
    need(all(n in entries for n in ['k780_compile.py','check.py','market.py','snapshot.py','snapshot.json','k780_build.json','README.md']),'manifest')
    return len(entries)
if __name__=='__main__':
    print('Verified files',manifest())
    history=prl_dist.validate(json.loads((base/'prl_history.json').read_bytes()))
    need({k:(v['windows'],v['maximum'],v['goal_hits']) for k,v in history.items()}==
       {'pooled':(477466,2760,0),'2.22.7':(175437,2760,0),'2.23.0':(215528,2717,0)},'history')
    import fp4_registry as registry,matched,stream_protocol as protocol
    plan=protocol.read(base/'stream_plan.json')
    need(len(plan['arms'])==52 and len(registry.pool())==44,'FP4 cases')
    need(plan['screen']['tags']==registry.pool() and plan['paired']['design']==matched.layout(),'trial plan')
    need(plan['main_manifests']==['f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344',
          '0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39'],'expected identities')
    for row in plan['input_controls']:
        raw=json.dumps(row['plan'],sort_keys=True,ensure_ascii=True,indent=2).encode('ascii')
        need(protocol.sha(raw)==row['lock']['plan'],'plan checksum')
    fixtures=protocol.read(base/'fp4_inputs.json')
    need(len({r['output_sha256'] for q in fixtures.values() for r in q['samples']})==36,'separate input sets')
    import contiguous,prl_power_pair as power
    cpu=contiguous.check(protocol.read(base/'cpu_transport.json'))
    need(cpu['shots']==86080 and cpu['words']==359635353600 and cpu['whole_tops'] is None and
         cpu['gate'] is None and cpu['mode']=='host','host-only')
    pairs,_=power.validate(protocol.read(base/'power_history.json'))
    need([pairs[-1][s]['receipts'] for s in ('high','low')]==[2303,2207],'receipt counts')
    probes=protocol.read(base/'warp_compile.json')
    need(len(probes)==8,'probe count')
    for key in ('q0','p2x4w8u32r','p4x2w8u32r','c4x64'):
        need(probes[key]['image']==plan['arms'][key]['image'],'marker control')
        for v in (probes[key],probes[key+'_m']):
            need(v['stores']==v['loads']==v['stack']==0 and v['warps']*v['nt']>0 and
                 sum(z['mma'] for z in v['loops'])==sum(z['mma'] for z in probes[key]['loops']),'marker machine code')
    import receipt_energy as energy
    first=energy.verify(protocol.read(base/'receipt_first.json'))['discovery']
    s=first['meters'][0];u=s['raw']['low_util']
    need([first['receipts'],first['close_spans'],first['time_to_job'],s['eligible'],u['total_low'],u['near_low'],u['shift_max']]
         ==[1308,4,27,255,207,179,22] and abs(s['equivalent_J']-6.90722542346)<1e-8,'first half')
    print(json.dumps(verify(),indent=2))
