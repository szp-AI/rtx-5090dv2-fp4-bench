"""Public, deterministic regeneration once the synthetic seeds are fixed."""
from pathlib import Path
import json,sys,secrets
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from check_arms import attach,need
def plan(n):
    if n<=0:raise ValueError('count')
    return [str(secrets.randbits(63)+(1<<63)) for _ in range(n+1)]
def prepare(folder,seeds):
    bits,q=attach(folder)
    need(len(seeds)>1 and len(set(seeds))==len(seeds) and all(2**63<=int(v)<2**64 for v in seeds),'nonce')
    doc=dict(device_run=False,seeds=seeds,ownership=[bits.places(w,k,510) for w,k in [(4,'0132'),(8,'0321'),(16,'0321')]],
             samples=[])
    data=[]
    for i,seed in enumerate(seeds):
        n=1 if not i else 32768
        x,y=q.probe(int(seed)) if not i else q.ref.witness(int(seed),n)
        _,info=q.case(x,y,n)
        checked=bits.check((x,y,n))
        need(checked['words']==4177920 and checked['errors']==0 and info['inputs']==checked['input_sha256']
             and checked['output_sha256']==info['outputs'][0][1] and info['ops']==(70093866270720 if i else 2139095040),'counts')
        need(not (y.view('<u4')==0x96969696).any(),'poison')
        for v in [*x,y]:v.flags.writeable=False
        doc['samples'].append(checked)
        data.append((x,y,n))
    need(len({v['output_sha256'] for v in doc['samples']})==len(data),'different inputs')
    return doc,data
def main():
    folder=Path(sys.argv[1]).resolve();dest=Path(sys.argv[2])
    prev=json.loads(dest.read_bytes()) if dest.exists() else None
    doc,_=prepare(folder,prev['seeds'] if prev else plan(4))
    if prev:need(prev==doc,'CPU references')
    else:
        with dest.open('xb') as f:f.write((json.dumps(doc,sort_keys=True,indent=2)+'\n').encode())
    print('CPU bit checks',len(doc['samples']),sum(v['words'] for v in doc['samples']))
if __name__=='__main__':main()
