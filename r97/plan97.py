"""Fix the nonuniform test matrix independently of every speed trial."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import witness97 as w
from witness97 import HERE,ROOT,base,digest,enc,pin,need,WORDS
MANIFEST='51b59415060b98ffa5596ac4a73748adc4ce3cb51ee3e572c72a29803ab33130'
R82='9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f'
R96_PLAN='f8c79b6175b61a86a2136433ad7260c9a1da27417b88d325011e1e3df6889ba9'
base.anchor('r82',R82)
sys.path.insert(0,str(ROOT/'r82'))
import choose82,plan96 as p
SMALL=['m2l','m2h','m2e','m4l','m4h','m4e']
WIDTHS=[64,128,256]
TAGS=p.TAGS+['c8x64']+SMALL
def payload():
    return w.review(json.loads(pin(HERE/'witness97.json',MANIFEST)))
def schema():
    proof=payload()
    q=p.schema();need(digest(enc(q))==R96_PLAN,'original screen')
    identity={k:[v['grid'],v['nt'],v['reg'],v['image'],v['width']] for k,v in q['arms'].items()}
    c=p.d.schema()['arms']['c8x64']
    identity['c8x64']=[c['grid'],c['nt'],c['reg'],c['image'],c['width']]
    for k,(r,body,route) in choose82.picks().items():
        identity[k]=[510,256,r['registers'],r['cubin_sha256'],8]
    need(set(identity)==set(TAGS) and len(set(v[3] for v in identity.values()))==15,'kernel set')
    options=[]
    for tag in TAGS:
        grid,nt,reg,h,width=identity[tag]
        need(grid*nt*width==32*32640,'work')
        for n in WIDTHS if tag in SMALL else [nt]:
            blocks=grid*nt//n
            need(blocks*n*width==32*32640 and blocks%170==0 and blocks//170*n*reg<=65536,'eligible')
            options.append([tag,blocks,n])
    return dict(r96=R96_PLAN,witness=MANIFEST,identity=identity,configurations=options,
        digests=[r['hashes'] for r in proof['cases']],words=WORDS,length=[1,32768],speed_test=False)
def order(q):
    for i in range(16):
        for n in q['length']:
            for j,(tag,grid,nt) in enumerate(q['configurations']):
                yield ['short' if n==1 else 'long',i,j,tag,grid,nt,n,q['digests'][i][2+(n>1)]]
def manifest():
    q=schema()
    roster=list(order(q))
    need(len(roster)==len(set(map(tuple,roster)))==864 and len(q['configurations'])==27,'complete')
    return dict(plan=digest(enc(q)),labels=digest(enc(roster)),binaries=len(TAGS),variants=27,
        calls=len(roster),checked_words=len(roster)*WORDS,speed_TOPS=None)
def acquire(q):
    inputs=[]
    for i,k in enumerate(w.SAMPLES):
        (x,d),short,long=w.make(*k)
        need([digest(v.tobytes()) for v in [x,d,short,long]]==q['digests'][i],'physical data')
        inputs.append(((x,d),short,long))
    return inputs
def sources():
    return {k:digest((HERE/k).read_bytes()) for k in ['witness97.py','plan97.py','run97.py','study97.py']}
if __name__=='__main__':print(manifest())
