"""CPU-only rejection tests for timing endpoints, pairing and aggregate claims."""
from pathlib import Path
import sys,copy,unittest
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import audit_exit as a
def corrupt(data,changes):
    branch=copy.deepcopy(data)
    for keys,v in changes:
        o=branch
        for key in keys[:-1]:o=o[key]
        o[keys[-1]]=v
    return branch
class Closure(unittest.TestCase):
    def test_boundaries(self):
        z=dict(policy='fanout',workers=6,alive=0,drained_ns=200,requested_ns=300,closed_ns=400,
           checked_ns=410,elapsed_definition='all six worker exits checked before serialization')
        q=a.clock(z,100,410,'fanout')
        self.assertEqual(q['total_extra_ns'],210)
        self.assertEqual(q['shutdown_ns'],200)
        for k,val in [('alive',1),('workers',5),('alive',False),('workers',6.0),('policy','lifo'),
            ('checked_ns',200),('closed_ns',299),('closed_ns',420),('requested_ns',199),
            ('requested_ns',200),('drained_ns',99),('elapsed_definition','before exit'),('omitted','exit')]:
            with self.subTest(k=k,val=val),self.assertRaises(ValueError):
                a.clock(dict(z,**{k:val}),100,410,'fanout')
        with self.assertRaises(ValueError):a.clock(z,100,200,'fanout')
    def test_source(self):
        scheme=a.read('scheme.json')
        a.study(scheme)
        for key,v in [('short',8),('long',86081),('final_wait_ns',0),('step_ns',20000000),
          ('delay_ns',1),('device_pass',True),('pcie_pass',True),('order',[]),('choice','fastest'),
          ('source',{}),('end','drained_ns'),('score','throughput'),('write_files_included',True)]:
            with self.subTest(changed=key), self.assertRaises(ValueError):a.study(dict(scheme,**{key:v}))
    def test_trial_order(self):
        scheme=a.read('scheme.json')
        p=a.read('pilot.json.gz')
        rows=p['entries'][:4]
        g=a.read('paired0.json.gz')[0]
        a.replay_group(g,rows,0,scheme['source'])
        with self.assertRaises(ValueError):a.replay_group(g,rows,1,scheme['source'])
        for keys,v in [(['runs',0,'meta','controls'],1),(['runs',0,'meta','endpoints','alive'],1),
              (['runs',1,'meta','elapsed_ns'],100),(['runs',1,'meta','device_pass'],True),
              (['runs',0,'fields','receipts'],'AAAA'),(['runs',0,'fields','samples'],'AAAA')]:
            with self.assertRaises(ValueError):a.replay_group(corrupt(g,[(keys,v)]),rows,0,scheme['source'])
    def test_selection(self):
        src=a.read('scheme.json')['source']
        p=a.read('pilot.json.gz')
        with self.assertRaises(ValueError):a.trials(dict(p,decision={}),src)
        with self.assertRaises(ValueError):a.trials(dict(p,entries=p['entries'][:-1]),src)
def changed(keys,value):
    def case(self):
        rows=[a.read(f) for f in ['full.json.gz','scheme.json','plan.json','lock.json','condition.json','run.json','pilot.json.gz']]
        x=corrupt(rows,[(keys,value)])
        policy=rows[-1]['decision']['policy']
        with self.assertRaises(ValueError):a.full(*x,policy)
    return case
if (root/'full.json.gz').is_file():
    for i,(path,v) in enumerate([
        ([0,'scope'],'hardware'),([0,'shots'],1),([0,'device_pass'],True),([0,'pcie_pass'],False),
        ([0,'batches'],0),([0,'words'],0),([0,'chunk'],64),([0,'input_bytes'],0),
        ([0,'hashed_raw_output_bytes'],1),([0,'after_due'],-1),([0,'service_over_period'],99999),
        ([0,'elapsed_ns'],1),([0,'final_tail_ns'],0),([0,'budget_margin_ns'],-10**18),
        ([0,'last_commit_ns'],1),([0,'checked_blocks',2,0],65),([0,'checked_blocks',3,1],0),
        ([0,'checked_blocks',0,2],1),([0,'checked_blocks',4,3],78),([0,'checked_blocks',5,4],10**15),
        ([0,'checked_blocks',1,5],69),([0,'checked_blocks',9,6],10**14),([0,'stats_ns','service','p95'],0),
        ([1,'source','host.dll'],'wrong'),([2,'external_reviewer'],True),([2,'device_pass'],True),
        ([3,'manifest'],'none'),([3,'plan'],'none'),([3,'unique_inputs'],2),([3,'precommitted_local_only'],False),
        ([4,'pilot'],'other'),([4,'lock'],'wrong'),([4,'policy'],'off'),([5,'endpoints','workers'],4),
        ([5,'endpoints','alive'],1),([5,'endpoints','closed_ns'],1),([5,'endpoints','checked_ns'],0),
        ([5,'endpoints','requested_ns'],0),([5,'endpoints','drained_ns'],0),([5,'process_ns'],-1),
        ([5,'elapsed_ns'],1),([5,'source'],'changed'),([5,'evidence','columns'],'')]):
        setattr(Closure,f'test_invalid_{i:02}',changed(path,v))
if __name__=='__main__':unittest.main()
