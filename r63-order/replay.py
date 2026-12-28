"""Offline only. Replay synthetic cases with both unmodified R63 review paths.
Nothing is written to a measurement directory. Only aggregates leave this test.
"""
import argparse
from hashlib import sha256
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys

PINS = {
    'r60':'aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708',
    'r61':'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542',
    'r62':'1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7',
    'r63':'31f3e01622183d4ce6a7de967240aba4ffd37173a2974691ec749d5d946da01f'
}


def need(ok,why):
    if not ok:
        raise ValueError(why)


def verify(root):
    for folder,pin in PINS.items():
        base=root/folder
        raw=(base/'SHA256SUMS').read_bytes()
        need(sha256(raw).hexdigest()==pin,'reviewed manifest')
        for line in raw.decode('ascii').splitlines():
            h,k=line.split('  ')
            need(Path(k).name==k and sha256((base/k).read_bytes()).hexdigest()==h,k)


def sensitivity(plan, record, score):
    """Call only after both original reviews. Never substitutes for either gate."""
    need(score['eligible'] and score['pick']==record['pick'], 'precondition')
    rows=record['rows']
    need(len(rows)==238,'schedule size')
    result={}
    for timer in ('wall_ns','event_ns'):
        ratios=[]
        for side in (0,1):
            means=[]
            for tag in ('q0',score['pick']):
                groups={128:[],256:[]}
                for i,r in enumerate(rows):
                    if (r['phase'],r['side'],r['tag'])==('holdout',side,tag):
                        need(r['count']==4,'work')
                        groups[plan['arms'][rows[i-3]['tag']]['nt']].append(r[timer])
                need(all(groups.values()) and sum(map(len,groups.values()))==32,'support')
                means.append(sum(Fraction(sum(g),len(g)) for g in groups.values())/2)
            ratios.append(float(means[0]/means[1]))
        result[timer]=ratios
    return result


def replay(root):
    verify(root)
    folder=root/'r63'
    sys.path.insert(0,str(folder))
    import trial24, audit24
    plan=trial24.frozen()
    need(plan['arms']['q0']['nt']==128 and
         all(a['nt']==256 for k,a in plan['arms'].items() if k!='q0'),'block sizes')
    # Alter only the synthetic input generator in memory. Its optional
    # tag-dependent history model stays off. The audits are not patched.
    src=(folder/'test24.py').read_text('utf8')
    marker='            stop=start+dt'
    need(src.count(marker)==1,'generator')
    inject=('            if count==4 and lag_batches and len(rows)>=lag_batches:\n'
            '                if q["arms"][rows[-lag_batches]["tag"]]["nt"]==256:\n'
            '                    dt+=penalty_ns\n')
    env=dict(__name__='synthetic_only',__file__=str(folder/'test24.py'))
    exec(compile(src.replace(marker,inject+marker),'synthetic-only','exec'),env)
    payload=[]
    results=[]
    for lag,delay in [(0,0),(1,10),(2,10),(3,8),(3,9),(3,10),(4,10)]:
        env.update(lag_batches=lag,penalty_ns=delay*10**6)
        record=env['synthetic'](plan,31_000_000)
        score=audit24.replay(plan,record)
        need(score['eligible'] and score['qualification'] is None and not score['all_four'],
             'scope of the synthetic test')
        flags={}
        for timer,items in score['score'].items():
            need(not any(v['absolute'] for v in items),'absolute trigger')
            flags[timer]=[v['gain'] for v in items]
            for side,v in enumerate(items):
                if not lag or lag<=2:
                    need(v['ratio']==1,'shorter memory')
                if lag==3 and delay==10:
                    need(v['gain'] and v['ratio']>1.02244,'third batch memory')
        results.append(dict(lag=lag,delay_ms=delay,selected=score['pick'],
                            relative=flags,signal=score['signal']))
        payload.append(json.dumps([record,score],separators=(',',':')))
    # Built-in Node test consumes exactly seven cases, including control
    # telemetry. It also mutates each count and checkpoint of the first.
    out=subprocess.check_output(['node','--permission','--allow-fs-read=.',
        'r63/independent24.cjs','--test'],input=('\n'.join(payload)+'\n').encode(),
        cwd=root,timeout=90)
    need(out.strip()==b'Synthetic time cases 7 rejections 729','Node audit')
    for case, line in zip(results,payload,strict=True):
        record,score=json.loads(line)
        if case['lag']==3:
            ratio=sensitivity(plan,record,score)
            need(all(r==[1.,1.] for r in ratio.values()),'stratified diagnostic')
            case['equal_weight_ratio']=ratio
    return dict(synthetic=True,device_run=False,qualification=None,
                cases=results,node_rejections=729)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    res=replay(a.release.resolve())
    if a.check:
        need(res==json.loads(a.check.read_bytes()),'replay mismatch')
        print('Matched seven synthetic cases in both reviews. No device data.')
    else:
        print(json.dumps(res,indent=2))
