"""Optional independent logical -> physical reindexing with the R32 source formula."""
from pathlib import Path
import sys,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from audit_full import load,check,replay
from reference_full import np,build_data,sha,TILES,WORDS

def run():
    doc=load(root/'hot02.json.gz')
    replay(doc)
    gold=build_data()
    check([t[-1] for t in gold]==doc['inputs'],'CPU fixtures')
    physical=np.arange(8)
    owners=physical^((physical&4)>>1)
    check(len(set(owners))==8,'lane bijection')
    checks=0
    for _,truth,_,meta in gold:
        q=truth.reshape(TILES,8,32,8)
        placed=np.empty_like(q)
        for p,logical in enumerate(owners):
            placed[:,p,:,:]=q[:,logical,:,:]
        hashes=sha(placed),sha(q)
        check(hashes[0]!=hashes[1],'witness')
        for r in doc['checks']:
            if r['seed']!=meta['seed']:continue
            check(r['physical']==hashes[0 if r['tag']=='r32map' else 1] and
                  r['digest']==hashes[1],'physical and logical outputs')
            checks+=1
    check(checks==18,'count')
    print('Rebuilt',WORDS*len(gold),'distinct fixture positions and',checks*WORDS,
          'physical/logical digest pairs including remapped warps.')
if __name__=='__main__':run()
