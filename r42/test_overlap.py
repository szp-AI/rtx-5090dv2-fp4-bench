"""Regression checks for raw-marker parsing and the published relative intervals."""
from pathlib import Path
import sys,copy,unittest
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import audit_overlap as a,locality_audit as l
archive=a.load(root/'offsets.json.gz')
other=a.old_data()
class Replay(unittest.TestCase):
    def test_reproduce(self):
        x=a.replay(archive,other)
        t=x['int8'];p=x['fp4']
        self.assertEqual((t['valid'],t['hits'],t['half'],t['middle'],t['multiple']),(9174,1294,103,0,0))
        self.assertEqual((p['valid'],p['hits'],p['middle']),(12147,0,0))
        self.assertEqual((t['control'],p['control']),(3570,9393))
        self.assertEqual((t['near_start'],t['near_end'],t['median_edge_ns']),(371,923,1984))
    def test_relative(self):
        # A hit may touch either end. Crossing a boundary is not a full segment.
        x=[0,20,40,340,360,380]
        self.assertEqual(l.inside(x,20,360,20,150),([[0,20,320],[320,20,0]],300))
        self.assertEqual(l.inside(x,21,359,20,150),([],300))
        self.assertEqual(l.inside(x,46,207,20,150),([],161))
        self.assertEqual(l.inside([0,30,61,90],0,90,20,150),([[0,30,60],[61,29,0]],0))
    def test_marker_groups(self):
        # Synthetic, non-contiguous group labels. Only relative group order matters.
        row=dict(requested=2,nt=128,grid=340,placement=dict(moved=0,sms=170,
              coincident=170,eligible=True),phase='forward',ids=[100+3*(i//8) for i in range(1360)],
              markers_ns=[[i%8,100+i%8] for i in range(1360)])
        self.assertEqual(len(l.entries(row)),170)
        for name in ('time','length','id','migration','coincident','duplicate','block'):
            r=copy.deepcopy(row)
            if name=='time':r['markers_ns'][3]=[30,30]
            if name=='length':r['markers_ns'][0].append(200)
            if name=='id':r['ids'][13]=r['ids'][0]
            if name=='migration':r['placement']['moved']=1
            if name=='coincident':r['markers_ns'][1]=[100,140]
            if name=='duplicate':r['ids']=r['ids'][:-1]
            if name=='block':r['ids'][0],r['ids'][8]=r['ids'][8],r['ids'][0]
            with self.assertRaises(ValueError):l.entries(r)
hit=next(i for i,r in enumerate(archive['detail']) if r['blocks']==2 and r['kind']=='int8')
def bad(path,value):
    def change(self):
        d=copy.deepcopy(archive);m=d
        for p in path[:-1]:m=m[p]
        self.assertNotEqual(m[path[-1]],value)
        m[path[-1]]=value
        with self.assertRaises(ValueError):a.replay(d,other)
    return change
m=['detail',hit]
w=m+['witnesses',0]
counts=m+['counts','other_cta_same_sm']
mutations=[(['controls',0,'ops'],0),(['controls',0,'observed'],1),(['controls',0,'gold'],'a'),
           (m+['seed'],0),(m+['median_ns'],1),(m+['cut_ns'],1),(m+['valid'],1),
           (m+['anchors'],2),(m+['total_duration_ns'],1),(m+['max_margin'],1),(m+['witnesses'],[]),
           (w+[0],1),(w+[1],-1),(w+[2],[]),(w+[2,0,0],-1),(w+[2,0,1],0),(w+[2,0,2],-1),
           (counts+['at_least_one'],10),(counts+['at_least_two'],1),(counts+['middle'],1),
           (counts+['margin_one'],1),(counts+['margin_half'],1),(counts+['same_long_ns'],0),
           (m+['all_peers','any'],0),(m+['all_peers','any_two'],100000)]
for i,item in enumerate(mutations):setattr(Replay,f'test_{i:02d}',bad(*item))
if __name__=='__main__':unittest.main()
