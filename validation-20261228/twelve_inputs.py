"""Freeze fresh, disjoint screen and mirror references without a CUDA context."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,sha,encode,save,read,WORDS
import fp4_choices as tools

def build(release,ref,keep=False):
    tools.setup(release)
    import preflight
    target=root/'twelve_inputs.json'
    fixed=read(target) if target.is_file() else None
    known=[*read(root/'fp4_inputs.json').values(),read(release/'r61'/'host.json')['inputs']]
    seen={s for doc in known for s in doc['seeds']}
    hashes={q['output_sha256'] for doc in known for q in doc['samples']}
    out={};items={}
    for phase in ('screen','test'):
        plan,mats=preflight.offline(ref,fixed[phase]['seeds'] if fixed else None)
        data=plan['inputs']
        need(not seen.intersection(data['seeds']),'repeated seed')
        seen.update(data['seeds'])
        for j,(m,q) in enumerate(zip(mats,data['samples'],strict=True)):
            (a,b),y,n=m
            need(n==q['rounds']==(1 if j==0 else 32768) and q['errors']==0 and q['words']==WORDS,'oracle')
            need(q['input_sha256']==[sha(a),sha(b)] and sha(y)==q['output_sha256'] not in hashes,'new observations')
            hashes.add(sha(y))
        out[phase]=data
        if keep:items[phase]=mats
        del mats
    if fixed is not None:need(out==fixed,'changed reference')
    else:
        need(not keep,'no precommitted reference')
        save(target,out,False)
    print('CPU only',sum(len(x['samples']) for x in out.values())*WORDS,'words',sha(encode(out)),flush=True)
    return items
if __name__=='__main__':build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
