"""CPU-only checks. No telemetry, hardware eligibility or output receipts."""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import argparse
import ast
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import history20 as h
from history20 import need
import compact


def extract(path,pin,names,**env):
    raw=path.read_bytes()
    need(sha256(raw).hexdigest()==pin,'source '+path.name)
    # Extract only deterministic CPU arithmetic from the two original files.
    defs=[n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name in names]
    need(len(defs)==len(names),'scoring functions')
    exec(compile(ast.Module(defs,[]),path.name,'exec'),env)
    return SimpleNamespace(**{name:env[name] for name in names})


def replay(plan,arms,protocol,scorer):
    rows=[]
    pick=None
    history=[]
    for phase,index,side,tag,count in plan:
        if phase=='prime' and pick is None:
            pool={r['tag'] for r in rows if r['phase']=='screen'}
            pick=protocol.choose(rows,pool)
        name=pick if tag=='pick' else tag
        delay=count==4 and sum(t==512 for t in (history[-1],history[-4]))==1
        duration=128_000_000+8_000_000*delay if count==4 else 32_000_000
        history.append(arms[name]['nt'])
        rows.append(dict(phase=phase,side=side,tag=name,index=index,count=count,
                         wall_ns=duration,event_ns=duration))
    answer=[]
    for side in (0,1,None):
        sub=[r for r in rows if r['phase']=='holdout' and (side is None or r['side']==side)]
        r=scorer.compare(sub,pick,'wall_ns')
        need(r==scorer.compare(sub,pick,'event_ns'),'synthetic clock symmetry')
        answer.append(r)
    return pick,answer


def check(root,left,right):
    plan_data=h.run(left)
    source=json.loads((left/'targets.json').read_bytes())
    original=source['schedule']
    proposal=compact.proposal(source)
    info=compact.review(proposal)
    need(info['plan_sha256']=='e3d112549dbe4ba64d72b2ac9b23821a68fce68fce1e554156d90bc4d2c75854',
         'proposal changed')
    timers=('wall_ns','event_ns')
    protocol=extract(root/'r61/protocol.py',
        '5c141b60f6b4083dec67283d78124a0ba9ee9f4ab37086c79e08c8c3063090f5',
        ['choose','speed'],need=need,Fraction=Fraction,OPS=h.OPS,TIMERS=timers)
    scorer=extract(left/'audit12.py',
        '372ad33a20fd30acc9c5e58b68d7a807148fce0fa27ec43159ba5f30ccc17450',
        ['compare'],need=need,F=Fraction,P=Fraction(25561,25000),p=protocol)
    for plan,key in [(original,'original'),(h.extended(original),'four_prior_control'),
                     (proposal,'compact')]:
        pick,results=replay(plan,source['arms'],protocol,scorer)
        if key!='compact':
            d=plan_data[key]
            need(pick==d['pick'],'rank')
            for rec,expected in zip(results,[*d['side'],d['combined']],strict=True):
                need(rec['gain']==expected['gain'] and rec['absolute']==expected['absolute'] and
                     [rec['baseline'],rec['candidate']]==expected['tops'],'arithmetic')
        else:
            need(all(q['ratio']==1 and not q['gain'] and not q['absolute'] for q in results),
                 'residual synthetic bias')
        print(key,pick,[round((q['ratio']-1)*100,6) for q in results])
    node=lambda src,*args:['node',HERE/src,*args]
    doc=json.loads(subprocess.check_output(node('cross_hash.cjs',left,right)))
    need(doc['builds']['image']['union']==120 and doc['selected']['image']['union']==39
         and doc['q0']['samePinnedArm'] and doc['inputs']['pair']['union']==29,'manifest scope')
    check=node('compact_check.cjs',left)
    def verify(rows,ok):
        r=subprocess.run(check,input=json.dumps(rows).encode(),capture_output=True,timeout=30)
        need(r.returncode==(0 if ok else 1),'structural check')
        if ok:
            data=json.loads(r.stdout)
            need(data['five_word_cells']==64 and data['launches']==info['launches'],'coverage')
        else:
            need(b'valid compact schedule' in r.stderr and not r.stdout,'unexpected failure')
    verify(proposal,True)
    for j in (0,13,20,48,51,52,80,150,226):
        edited=[list(r) for r in proposal]
        edited[j][3]='pick' if edited[j][3]=='q0' else 'q0'
        verify(edited,False)
    print('Nine changes rejected. Arithmetic and static schedules only.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('r62',type=Path)
    p.add_argument('validation',type=Path)
    args=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    check(args.root.resolve(),args.r62.resolve(),args.validation.resolve())
