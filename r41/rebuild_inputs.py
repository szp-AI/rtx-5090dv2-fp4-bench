"""Regenerate released numerical fixtures with NumPy, without a GPU library."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from fixture import generate,configure,SEEDS,sha,np
from audit_lt import read,audit,manifest,need
def main():
    manifest()
    doc=read(root/'measurements.json.gz')
    facts=audit(doc)
    configure()
    used=set()
    for ref in doc['inputs']:
        k=ref['kind'];i=SEEDS.index(ref['seed'])
        host,m=generate(k,i)
        need(ref==m,'rebuilt metadata')
        out=host[-1]
        g=out if doc['layout'][-1]=='R' else np.ascontiguousarray(out.T)
        h=sha(g)
        for j,r in enumerate(doc['checks']):
            if (k,ref['seed'])==(r['kind'],r['seed']):
                need(h==r['sha256'],'orientation and output')
                used.add(j)
        del host,g,out
    need(used==set(range(facts['host_checks'])),'host verification coverage')
    print('CPU inputs and oriented golds match',len(doc['inputs']),len(used))
if __name__=='__main__':main()
