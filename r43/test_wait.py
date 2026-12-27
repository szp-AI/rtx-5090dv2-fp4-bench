"""Tamper checks on recorded paired runs and the new 86,080-shot timing evidence."""
import sys,copy,unittest
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import audit_wait as a
pair=a.read('paired0.json.gz')
study=a.read('study.json')
mixed=a.read('pilot.json.gz')
class Timings(unittest.TestCase):
    def test_paired(self):
        s=a.load_trials()
        self.assertEqual(s['paired']['wins'],16)
        x,y=s['paired']['summary']['results'].values()
        self.assertEqual((x['shots'],y['shots'],x['late'],y['late'],x['over'],y['over']),(2048,2048,738,7,237,7))
        self.assertGreater(y['cpu_fraction'],x['cpu_fraction'])
    def test_mixed(self):
        rows=mixed['entries']
        for k,v in [('decision',{}),('plan','x'),('entries',rows[:-1])]:
            with self.assertRaises(ValueError):a.check_plan(dict(mixed,**{k:v}),rows,study)
        for k,v in [('device_pass',True),('pcie_pass',True),('release_ns',0),
                    ('order',[]),('shape',[8,4,64]),('source',{}),('full',86081)]:
            with self.assertRaises(ValueError):a.check_plan(mixed,rows,dict(study,**{k:v}))
    def test_controls(self):
        for key,v in [('process_ns',0),('slack_ns',1),('fields',{'receipts':'AAAA','samples':'AAAA','finals':'AAAA'})]:
            z=copy.deepcopy(pair);z[0]['runs'][0][key]=v
            with self.assertRaises(ValueError):a.replay(z)
        for key,v in [('controls',0),('device_pass',1),('commands_gpu',True),('source','f'*64),
              ('flag','pilot'),('chunk',65536),('pace_ns',0),('model_delay_ns',0),('samples',32)]:
            z=copy.deepcopy(pair);z[0]['runs'][0]['meta'][key]=v
            with self.assertRaises(ValueError):a.replay(z)
        for action in ('swap','drop','raw','repeat'):
            z=copy.deepcopy(pair)
            if action=='swap':z.reverse()
            if action=='drop':z[0]['runs'].pop()
            if action=='raw':z[0]['expected']=z[1]['expected']
            if action=='repeat':z[1]=z[0]
            with self.assertRaises(ValueError):a.replay(z)
    def test_release(self):
        if not (root/'full.json.gz').exists():self.skipTest('awaiting full capture')
        s=a.main()
        self.assertEqual((s['full']['shots'],s['full']['words']),(86080,359635353600))
def mutation(field,value):
    def test(self):
        args=list(map(a.read,['full.json.gz','study.json','plan.json','lock.json','condition.json','run.json']))
        parent=args
        for name in field[:-1]:parent=parent[name]
        self.assertNotEqual(parent[field[-1]],value)
        parent[field[-1]]=value
        if field[0]==0:
            args[5]['data']={k:v for k,v in args[0].items() if k!='checked_blocks'}
        with self.assertRaises(ValueError):a.final(*args)
    return test
if (root/'full.json.gz').is_file():
    for i,(field,val) in enumerate([
       ([0,'shots'],1),([0,'words'],0),([0,'batches'],64),([0,'input_bytes'],0),
       ([0,'hashed_raw_output_bytes'],0),([0,'model_delay_ns'],0),([0,'pace_ns'],0),
       ([0,'after_due'],-1),([0,'service_over_period'],-1),([0,'over_64_span'],-1),
       ([0,'checked_blocks',1,0],1),([0,'checked_blocks',9,1],0),
       ([0,'checked_blocks',8,2],0),([0,'checked_blocks',8,3],70),
       ([0,'checked_blocks',8,4],10**12),([0,'checked_blocks',8,5],166),
       ([0,'checked_blocks',8,6],10**15),([0,'last_commit_ns'],1),([0,'elapsed_ns'],1),
       ([0,'budget_margin_ns'],-10**17),([0,'stats_ns','service','min'],10**14),
       ([0,'pcie_pass'],True),([0,'device_pass'],True),([0,'context'],'0'*64),
       ([1,'source','host.dll'],'0'*64),([2,'external_reviewer'],True),
       ([2,'native_source'],'bad'),([2,'device_pass'],True),
       ([3,'manifest'],'0'*64),([3,'plan'],'0'*64),([3,'unique_inputs'],1),
       ([4,'pilot'],'0'*64),([4,'arm_ns'],0),([5,'process_ns'],0),([5,'slack_ns'],0)]):
        setattr(Timings,f'test_damage_{i:02d}',mutation(field,val))
if __name__=='__main__':unittest.main()
