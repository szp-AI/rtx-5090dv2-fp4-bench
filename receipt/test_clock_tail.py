"""Synthetic single-device timelines. No access to private data."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import argparse
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import clock_tail as c
from test_receipt_tail import fixture, session

EPOCH=1000000
LEFT=EPOCH+60
FOLDER=c.rt.DEFAULT


def project(d):
    series=[]
    for p in d['parts']:
        rows=[[r[0]+EPOCH,*r[1:]] for r in p['reports']]
        ev=[[t+EPOCH,c.NAMES[k]] for t,k,*_ in p['outcomes']]
        series.append(dict(a=p['first']+EPOCH,z=p['last']+EPOCH,reports=rows,events=ev))
    span=series[-1]['reports'][-1][0]-series[0]['reports'][0][0]
    return series,dict(ticks_per_second=c.HZ,span_ticks=span*c.HZ,steps=[])


def one(ticks):
    return dict(schema='peakminer-numeric-1',unit=c.UNIT,parts=[session(0,86580,60,86580,ticks)])


class Reconcile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review=c.rt.upstream(FOLDER)

    def score(self,d,s,clock,seconds=c.DAY):
        return c.compare(d,EPOCH,s,clock,LEFT,seconds,self.review)

    def test_exact_limit(self):
        limit=c.margin_ns(3837)
        self.assertEqual(limit,1558851102)
        for n in range(3836,3840):
            for dt in (-1,0,1):
                ns=c.DAY*c.NS+c.margin_ns(n)+dt
                value=Fraction(n*c.UNIT*c.NS,ns)
                self.assertEqual(c.required(ns)<=n,value>=c.RATE)
                self.assertEqual(value>=c.RATE,dt<=0)

    def test_backstep_preserves_primary(self):
        d=fixture(3837)
        s,m=project(d)
        m['steps']=[[100*c.HZ,97*c.HZ]]
        r=self.score(d,s,m)
        self.assertEqual((r['nominal_minimum'],r['accepted'],r['supported']),(3837,3837,3837))
        self.assertEqual(r['clock_sensitivity']['same_labels_minimum'],3838)
        self.assertEqual(r['clock_sensitivity']['elapsed_receipt_range'],[3837,3837])
        self.assertIsNone(r['qualified'])
        self.assertIsNone(r['pool_verified'])

    def test_duplicate_before_restart(self):
        d=fixture(3836)
        d['parts'][0]['outcomes'].append([43202,'ok',15,None])
        s,m=project(d)
        r=self.score(d,s,m)
        self.assertEqual((r['accepted'],r['supported'],r['unresolved']),(3837,3836,1))
        self.assertEqual(r['clock_sensitivity']['elapsed_receipt_range'],[3836,3837])
        self.assertEqual(r['gap_s'],5)

    def test_edges_and_repeated_seconds(self):
        d=one([60,61,62,63,86456,86457,86457,86458,86459,86460,86461])
        s,m=project(d)
        for shift in (-3,0,2):
            m['steps']=[[90*c.HZ,(90+shift)*c.HZ]]
            r=self.score(d,s,m)
            self.assertEqual(r['accepted'],9)
            hits=[t for t,*_ in d['parts'][0]['outcomes']]
            direct=[sum(60+x<t<=86460+shift+y for t in hits)
                    for x in (-1,0,1) for y in (-1,0,1)]
            self.assertEqual(r['clock_sensitivity']['elapsed_receipt_range'],[min(direct),max(direct)])

    def test_later_report_same_process(self):
        d=one([63,86460])
        s,m=project(d)
        for rows in (d['parts'][0]['reports'],s[0]['reports']):
            rows[-3][2]=1
        self.assertEqual(self.score(d,s,m)['supported'],2)
        d['parts'][0]['reports']=d['parts'][0]['reports'][:-2]
        r=self.score(d,s,m)
        self.assertEqual((r['supported'],r['unresolved']),(1,1))
        self.assertIsNone(r['clock_sensitivity'])

    def test_clock_ambiguity(self):
        d=fixture()
        s,m=project(d)
        for a,b in [(86401,86399),(86400,86404),(2,-3)]:
            m['steps']=[[a*c.HZ,b*c.HZ]]
            r=self.score(d,s,m)
            self.assertIsNone(r['clock_sensitivity'])
            self.assertEqual(r['accepted'],3836)

    def test_partial_day_and_disagreement(self):
        d=one([90,100,101])
        s,m=project(d)
        for field in ('counter','event','unit','clock','session','order','coverage'):
            a,b,e=deepcopy((d,s,m))
            if field=='counter': b[0]['reports'][1][2]+=1
            if field=='event': b[0]['events'][0][0]+=1
            if field=='unit': a['unit']=2**52
            if field=='clock': e['span_ticks']-=1
            if field=='session': b[0]['a']-=1
            if field=='order': e['steps']=[[12345,12121],[11111,11111]]
            if field=='coverage':
                a['parts'][0]['reports']=a['parts'][0]['reports'][:730]
                self.assertEqual(self.score(a,b,e,43200)['scope'],'first_half_only')
            with self.subTest(field=field):
                self.assertRaises(ValueError,self.score,a,b,e)


if __name__=='__main__':
    cli=argparse.ArgumentParser(add_help=False)
    cli.add_argument('--validation-dir',type=Path,default=FOLDER)
    a,rest=cli.parse_known_args()
    FOLDER=a.validation_dir
    unittest.main(argv=sys.argv[:1]+rest)
