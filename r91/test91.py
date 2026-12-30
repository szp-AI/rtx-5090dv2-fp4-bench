"""Cross-check the baseline warm-up, exact estimands, and two failure models."""
from pathlib import Path
import sys,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fault91 import plan,score,need,HERE,TAGS,enc,sha,AMPLITUDES,trace
from match91 import contrast,limits,positions
from sensitivity91 import exposure
def reject(f,*args):
    try:f(*args)
    except (ValueError,TypeError):return
    raise AssertionError('bad argument')
def bind():
    q=plan('forward')
    warm=[TAGS[(slot+idx+rank)%8] for idx in range(3) for rank in range(3) for slot in range(8)]
    full=warm+[v['tag'] for v in q]
    need(sha(enc(full))=='ce15a7e26dd8cbfaf4a75af351e06d5d5ea387566cd465d82adac78b43cc5f2e','pinned prefix')
    for j,x in enumerate(q):
        need(tuple(TAGS.index(t) for t in full[68+j:72+j])==x['past'],'carryover')
    need(len(q)==1152,'warm prefix')
    bad=0
    for style in ('forward','reverse','paired'):
        for j in range(0,1152,64):
            v=trace(style,AMPLITUDES[0])[j:j+64]
            # One-column change breaks the exact layout for this score.
            v[4],v[5]=v[5],v[4]
            reject(score.block,v);bad+=1
    return bad
def corners():
    vals=[30500000]*24
    for changes in ([0],[],[None],[False],[3.0],[2000000000],['1']):
        reject(contrast,vals[:-1]+changes)
    reject(limits,[1,2,3,4,5])
    reject(limits,[False]*6)
    reject(list,positions(1,128));reject(list,positions(2,32))
    n=0
    for lag in range(1,13):
        need(exposure(7,256,lag,1)==0,'matched history');n+=1
    # The filter cannot remove a drift of arbitrary order. For time in
    # nanoseconds and local slot j, a cubic term at one probe can survive.
    err=contrast([30500000+100*j**3 for j in range(24)])-contrast(vals)
    need(err==25*100*(23-12)*(23-17)*(23-22),'cubic signal')
    # Within the lag-12 model, overlaid quadratic terms vanish.
    for a,b,c in itertools.product((-197,0,219),(-19813,0,16882),(-190707,0,210000)):
        t=[v+a*j*j+b*j+c for j,v in enumerate(vals)]
        need(contrast(t)==0,'nuisance polynomial');n+=1
    need(limits([650000*25]*6)==[650000]*3 and limits([649999*25]*6)==[649999]*3,'threshold')
    return n
def main():
    need(len(sys.argv)==1,'no files')
    bad=bind();n=corners()
    print('1152 baseline launches,',bad,'altered layouts rejected,',n,'nuisance cases, cubic drift survives')
if __name__=='__main__':main()
