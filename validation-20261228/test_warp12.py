"""Test both layouts on all output coordinates and compare the documentation diagrams."""
from pathlib import Path
import sys,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from warp12_geometry import need,ORDER,WARPS,DIR,layout,digest,inspect
def test(kind,summary):
    # Every warp writes 12*32*4 outputs. Compare the inverse permutation
    # reconstructed by JavaScript against the little-endian digest.
    n=510*8192
    hops=bytearray(n*4)
    marked=bytearray(n)
    local={}
    table={}
    for w in range(WARPS):
        for j,(p,r,c)in enumerate(layout(kind,w)):
            if p<3:
                local.setdefault(w,len(local))
                table[p,r,c]=format(local[w],'X')
            for lane in range(32):
                base=p*8192+(r*16+lane//4)*64+c*8+2*(lane%4)
                src=(12*w+j)*128+lane*4
                for i,offset in enumerate((0,1,512,513)):
                    need(not marked[base+offset],'duplicate')
                    marked[base+offset]=1
                    struct.pack_into('<I',hops,(base+offset)*4,src+i)
    need(all(marked) and len(local)==16,'coverage')
    diagram='\n'.join('   '.join(''.join(table[p,r,c]for c in range(8))for p in range(3)) for r in range(8))
    need(diagram in summary,'published ownership map')
    rejected=0
    for slot in (0,1359,1360,1699,1700,2039,2040,2379,2380,2719):
        for bad in (None,(-1,7,1),(510,0,0),(1,8,0),(0,0,8)):
            def change(tag,w):
                cells=layout(tag,w)
                if w==slot:cells[0]=bad or cells[1]
                return cells
            try:inspect(kind,change)
            except ValueError:rejected+=1
            else:raise ValueError('invalid fragment accepted')
    need(rejected==50,'controls')
    return digest(hops)
if __name__=='__main__':
    need(sys.argv[1:]==['--pipe'],'pipe to test_warp12.cjs')
    for k in ORDER:print(k,test(k,(DIR/'warp12.md').read_text('utf8')))
