"""Test the analysis with in-memory controls only."""
from pathlib import Path
import sys,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evaluate as ev
import test_policy as mock
from evaluate import need
def main():
    p=ev.review.frozen()
    ev.static(p)
    rejected=0
    for i in range(12):
        def ns(phase,idx,side,tag):
            if tag=='q0':return 31_000_000
            if tag=='q0_repeat':return 31_000_000+idx*2000-6500
            if tag=='c8x128' and phase=='screen':return 30_000_000
            return 31_200_000 if phase=='screen' else 29_000_000+i*290000+idx*12000+side*3400
        doc=mock.synthetic(p,ns)
        x=ev.report(p,doc)
        need(x['result']['selected']=='c8x128' and not x['continuous_test'] and not x['result']['qualification'],'scope')
        need(x['metrics']['wall_ns']['faster_both_count']==(6 if i<7 else 0),'paired count')
        for cmd in ['holdout','input','jump','idle','dropped','lost','extra','replaced','capacity']:
            w=copy.deepcopy(doc)
            if cmd=='holdout':w['rows'][67]['tag']='mismatch'
            elif cmd=='input':w['rows'][92]['index']=1
            elif cmd=='jump':w['checkpoints'][50][0]+=2_000_000_000
            elif cmd=='idle':w['samples'][10]['util']=25
            elif cmd=='dropped':w['checkpoints'].pop(19)
            elif cmd=='lost':w['samples']=w['samples'][:13]+w['samples'][-2:]
            elif cmd=='extra':w['rows'].append(w['rows'][-1])
            elif cmd=='capacity':w['device_capacity']['q0']=4
            else:w['input_contract']='0'*64
            try:ev.report(p,w)
            except ValueError:rejected+=1
            else:raise ValueError('undetected '+cmd)
    need(rejected==108,'coverage')
    print(json.dumps(dict(host_only=True,simulations=12,rejected=rejected)))
if __name__=='__main__':main()
