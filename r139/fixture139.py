"""In-memory cases. No disk records, device access, evidence signing or reporting of speed."""
from contextlib import ExitStack,redirect_stdout
from types import SimpleNamespace as Bag
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import base139 as t,session139 as run,review139 as view,control139 as c
from base139 import need,enc,sha,ms137,TAGS
import test97,test96,testlink83,test93,profile130
def test_case(k,nominate=False,edge=False):
    if k==97:d=test97.full()
    elif k==96:
        fn=test96.fixture
        with patch.object(test96,'fixture',lambda i:fn(int(nominate))):d=test96.full()
    elif k==83:d=testlink83.build()
    else:d=test93.metered('m2e',128,k)
    # The original matched case was exactly on the 650000 ns threshold for ideal clocks.
    # Exercise that boundary and a separate positive control with 16 ns of event margin.
    for r in d['rows']:
        extra=16 if k=='matched' and not edge and r['tag']=='m2e' else 0
        r['event_ns']=ms137.from_float(r['event_ns']-extra)
    for g in d.get('groups',[]):g['event_ns']=list(map(ms137.from_float,g['event_ns']))
    return d
def evaluate(k,doc):
    if k==97:return t.numeric.study97.review_run(doc)
    if k==96:return t.draw.study96.review_run(doc)
    if k==83:return t.screen.study83.review_run(doc)
    return t.link93.grade93.review_run(doc,k,doc['screen'],(doc['arm'],doc['width']),doc['previous'])
def sample_board(doc):
    queries=doc['paired_queries']
    obs=[[3]*6 for _ in queries]
    return t.b.paired.epoch.evidence(doc,obs,len(queries)+5,2)
def state(d,k):
    return dict(board=sample_board(d),transfers=view.transfer_counts(k,len(d['rows'])))
def fake(k,d):
    need(k in TAGS,'stage')
    return [testlink83.export(d),testlink83.export(state(d,k))]
def rejection(f,*args):
    try:f(*args)
    except (AssertionError,ValueError,RuntimeError):return 1
    raise AssertionError('expected rejection')
def parent_inputs():
    q=t.plans()
    data=dict(plans=q,profiler=(None,None,None))
    files={};reports={};cases={}
    for k in TAGS:
        d=test_case(k)
        data['profiler']=(None,None,d.get('host_sizes'))
        initial=run.create(k,data,files,reports)
        if k in ('matched','drawn'):
            d.update(screen=initial['screen'],previous=initial['previous'])
        need(all(d[x]==y for x,y in initial.items() if x not in
            ('rows','draws','groups','input_readback','complete')),'host document')
        summary=evaluate(k,d)
        need(view.tie(k,d,state(d,k))['polls']==len(d['samples']),'linkage')
        reports[k]=summary
        files[k]=fake(k,d)
        cases[k]=d
    need(view.next_stage(list(files),reports) is None and reports['drawn']['passes'] is True,'complete cases')
    return q,files,reports,cases
class Context(profile130.Fake):
    def __init__(self,k,d,fault=None):
        z=dict(d,availability_bytes=d.get('availability_bytes',20))
        super().__init__(z,fault)
        self.k=k;self.log=[];self.queries=[];self.draws=0;self.t0=0
        self.q=Bag(SYS=Path('test'))
        self.tagged=False
    def occupancy(self,ptr,tag,nt,zero):
        need(zero.value==0,'occupancy memory')
        j=len(self.queries)
        if self.k==97:
            item=self.recipes[97]['configurations'][j]
            need(item[0]==tag and item[2]==nt,'binary shape')
            v=self.z['capacity'][j]
        else:
            width=t.screen.SIZES[j//8]
            need(t.screen.TAGS[j%8]==tag and nt==t.C.shape(tag,width)[1],'width')
            v=self.z['capacity'][str(width)][tag]
        self.queries.append([tag,nt])
        ptr._obj.value=v
    def one_bit(self,n):
        j=self.draws
        need(n==1 and self.path.is_file(),'exclusive before first draw')
        position=88+400*(j//336)+j%336 if self.k==96 else 80+9*j
        need(len(self.doc['rows'])==position,'draw after common prefix')
        self.draws+=1
        return self.z['draws'][j][1]
    def push(self):
        need(not self.tagged,'overlap')
        self.tagged=True
    def pop(self):
        need(self.tagged,'range underflow')
        self.tagged=False
    def invoke(self,doc,data):
        self.recipes=data['plans']
        self.doc=doc
        data.update(profiler=(self,self.api,self.z.get('host_sizes')))
        with TemporaryDirectory() as tmp,ExitStack() as ctx:
            self.path=Path(tmp)/'test.lock'
            def path(k,arm=None,width=None):
                need(k==self.k and (k==96 or (arm,width)==('m2e',128)),'physical lock path')
                return self.path
            ctx.enter_context(patch.object(c,'ct',Bag(WinDLL=self.WinDLL,byref=t.u.ref)))
            ctx.enter_context(patch.object(c,'locks',path))
            ctx.enter_context(patch.object(c,'secrets',Bag(randbits=self.one_bit)))
            ctx.enter_context(redirect_stdout(StringIO()))
            with ExitStack() as es:
                counts=c.phase(es,self,doc,data,self,self.k)
            need(self.draws==len(self.z.get('draws',[])) and self.path.exists()==(self.draws>0),'draw series')
            need(self.groups==len(self.z.get('groups',[])) and not self.tagged,'profiled series')
            if self.groups:
                need(self.events[0]=='initialize' and self.events[-1]=='ProfilerDeInitialize','lifetime')
            if self.draws:
                expected=dict(plan=doc['plan'],assigned='one trial') if self.k==96 else [doc['screen'],doc['previous'],doc['arm'],doc['width']]
                need(self.path.read_bytes()==enc(expected),'lock value')
                try:c.reserve(self.path,doc,self.k)
                except FileExistsError:pass
                else:raise AssertionError('reuse')
        return counts
