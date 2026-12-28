"""Generate an optional, CPU-only design for a future three-panel comparison.

Usage: python -I -B compact.py R62_DIRECTORY [--plan]
No candidate is run. Do not rescore the original trial with a different plan.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import history20 as h
from history20 import need

RING='00010111000110110010011111010100'
ORDER=(0,1,2,7,4,3,6,5)


def layers():
    groups=[]
    for s in (RING,RING.translate(str.maketrans('01','10'))):
        need(len({(s+s)[i:i+5] for i in range(32)})==32,'five-bit cycle')
        for i in range(32,64,8):
            f=(s*3)[i-4:i+8]
            r=(s*3)[i:i+12][::-1]
            need(f[4:]==r[4:][::-1] and f[4:].count('1')==4,'paired score')
            groups.append((f,r))
    return [groups[i] for i in ORDER]


def proposal(doc):
    # Preserve layout checks of both binaries. Filter unscored warm-up and
    # screening to a preassigned representative of each formal path pair.
    src=doc['schedule']
    result=[r for r in src[:78] if r[0]=='layout' or r[3]=='q0' or '0132' in r[3]]
    need(len(result)==48,'preselection')
    prior=''
    for j,pair in enumerate(layers()):
        for offset in (0,10):
            _,index,side,_,_=src[78+j*20+offset]
            code=pair[side]
            # The last scored batch of the previous layer may provide lag
            # four. Always issue the three closest primers on the new input.
            n=3 if prior and prior[-1]==code[0] else 4
            for k,b in enumerate(code[4-n:]):
                result.append(['prime' if k<n else 'holdout',index,side,'pick' if b=='1' else 'q0',4])
                prior+=b
            need(prior[-12:]==code,'real previous row')
    return result


def review(plan):
    need(len(plan)==227 and sum(r[-1] for r in plan)==848,'volume')
    names={'q0','pick'}
    distribution=Counter()
    costs=Counter()
    by_position=Counter()
    by_input=Counter()
    triples={}
    slots={}
    changed=0
    for i,(phase,n,side,tag,shots) in enumerate(plan):
        if phase!='holdout':
            continue
        prior=plan[i-4:i]
        pos=by_input[n,side,'q0']+by_input[n,side,'pick']
        by_input[n,side,tag]+=1
        need(all(t[3] in names for t in prior) and
             all(t[1]==n and t[2]==side for t in prior[1:]),'history')
        word=''.join(str(int(t[3]=='pick')) for t in prior)+str(int(tag=='pick'))
        distribution[side,word]+=1
        triples.setdefault((n,side),set()).add(word[-3:])
        slots.setdefault((side,pos),set()).add(word[-3:])
        changed+=prior[0][1]!=n
        by_position[side,pos,tag]+=1
        costs[side,tag]+=h.BASE+h.DELAY*(word[0]!=word[3])
    need(len(distribution)==64 and set(distribution.values())=={2},'all four preceding arms')
    need(len(by_input)==len(by_position)==32 and
         set(by_input.values())==set(by_position.values())=={4},'pair coverage')
    need(set(costs.values())=={32*h.BASE+16*h.DELAY},'lag interaction')
    coverage=Counter(map(len,triples.values()))
    need(coverage=={5:6,6:8,8:2} and set(map(len,slots.values()))=={4}
         and changed==7,'coverage tradeoff')
    return dict(input_triple_coverage=dict(coverage),per_position_triples=4,
                cross_input_lag4=changed,batches=len(plan),launches=848,scored=512,prep=sum(r[0]=='prime' for r in plan),
                output_words=848*4_177_920,model_ns_each=costs[0,'q0'],
                plan_sha256=sha256(json.dumps(plan,separators=(',',':')).encode()).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('r62',type=Path)
    p.add_argument('--plan',action='store_true')
    args=p.parse_args()
    raw=(args.r62/'targets.json').read_bytes()
    need(sha256(raw).hexdigest()==h.PIN,'plan')
    plan=proposal(json.loads(raw))
    info=review(plan)
    if args.plan:
        print(json.dumps(plan,separators=(',',':')))
        return
    cmd=['node',HERE/'compact_check.cjs',args.r62]
    other=json.loads(subprocess.check_output(cmd,input=json.dumps(plan).encode(),timeout=30))
    print(json.dumps(dict(device_run=False,qualification=None,design=info,independent=other),indent=2))


if __name__=='__main__':
    main()
