"""CPU only. All reader names, continuity sequences, and timings are synthetic."""
from contextlib import ExitStack
from pathlib import Path
import sys,os,ast,inspect,itertools,gzip,base64,copy
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bound_pair as bp,bound_screen as run
import pdh_pair as pp,pdh_spacing as ps,six_rehearse as one,mosaic_test as two
from stream_protocol import need,encode
def rejects(f,*args):
    try:f(*args)
    except (ValueError,RuntimeError,KeyError):return 1
    raise AssertionError('accepted negative case')
def equivalent(fn):
    """Compare ordered statements, including all try/finally paths and checks."""
    class Compare(ast.NodeTransformer):
        def visit_Attribute(self,n):
            if isinstance(n.value,ast.Name) and n.value.id=='app':
                return ast.Name(id=n.attr,ctx=ast.Load())
            return self.generic_visit(n)
        def visit_Call(self,n):
            if ast.unparse(n)=='link.attach(eng)':return ast.Name(id='eng',ctx=ast.Load())
            return self.generic_visit(n)
        def visit_Expr(self,n):
            if ast.unparse(n).startswith('link.mark('):return None
            return self.generic_visit(n)
        def visit_If(self,n):
            if not n.orelse and len(n.body)==1 and ast.unparse(n.body[0]).startswith("print('Checked'"):return None
            return self.generic_visit(n)
    raw=ast.parse(inspect.getsource(fn)).body[0].body
    items=[]
    for statement in raw:
        if ast.unparse(statement)=='link = bp.Link(local, mode)':continue
        items.append(ast.dump(Compare().visit(statement)))
        if ast.unparse(statement).startswith("save(out / 'summary.json'"):break
    return items
BIND=(13,frozenset([13,17]))
def key(i,card=13,kind='3d',node=0):
    pid=101 if os.getpid()!=101 else 102
    return f'pid_{pid}_luid_0x00000000_0x{card:08x}_phys_{node}_eng_{i}_engtype_{kind}'
def names(mask):
    if mask==0:return None
    return {key(i):(0,0.4)for i in range(3)if mask&(1<<i)}
def groups():
    good={};bad=0
    for a,b in itertools.product(range(8),repeat=2):
        actual=bp.Join(BIND)
        try:actual.step(names(a),names(b))
        except ValueError:
            need(not ((a or b)&(b or a)),'incorrect pair failure')
            bad+=rejects(actual.step,names(1),names(1));continue
        need((a or b)&(b or a),'incorrect pair pass')
        good[a,b]=actual
    small=dict(sequences=64**3,available=0,linked=0,whole=0,target_gap=0,reader_gap=0,both_gap=0)
    # After validating each two-step Join transition, reuse it for the three-step enumeration.
    edge=set()
    for old,pos in good.items():
        for new in good:
            q=copy.deepcopy(pos)
            try:q.step(*(names(k) for k in new))
            except ValueError:continue
            edge.add((old,new))
    for u,v,w in itertools.product(good,repeat=3):
        points=[u,v,w];small['available']+=1
        both=[(x or y)&(y or x)for x,y in points]
        live=[bool(x)+2*bool(y)for x,y in points]
        x,y,z=both;i,j,k=live
        lnk=bool(x&y and y&z);src=bool(i&j and j&k)
        need((lnk and src)==((u,v)in edge and (v,w)in edge),'graph')
        if not (lnk and src):
            small['both_gap' if not(lnk or src)else 'reader_gap' if lnk else 'target_gap']+=1
        else:
            small['linked']+=1
            if x&y&z and i&j&k:small['whole']+=1
    return small,bad
def exercise():
    # Both distinct readers go through the actual spacing, union and external-load code.
    class Sim:
        def __init__(self,rows):self.rows=rows;self.count=0
        def reader(self,stack):
            i=self.count;self.count+=1
            seq=iter(self.rows[i])
            def poll():
                raw=next(seq)
                if raw is None:raise RuntimeError(pp.MISSING)
                if isinstance(raw,Exception):raise raw
                return raw
            return poll
    def check(left,right):
        join=bp.Join(BIND);doc=dict(samples=[])
        with ExitStack()as stack:
            channel=bp.Channel(Sim([left,right]),join)
            read=pp.Pair(ps.Stagger(channel,doc),doc).reader(stack)
            for a,b in zip(left,right,strict=True):
                before=copy.deepcopy((a,b))
                need(read()==pp.combine([a,b]) and before==(a,b),'changed external rows')
        return bp.check(join.history,doc['pdh_pair']['reads'])
    a=names(1);b=names(2);c=names(3)
    r=check([a,c,None],[a,c,b])
    need(r['paired']==2 and r['single']==1 and r['full_rows']==0 and r['full_readers']==1,'stagger')
    r=check([a,a,a],[None,a,None])
    need(r['paired']==1 and r['full_rows']==r['full_readers']==1,'second absent')
    first={**a,key(3):(0xc0000bba,0)}
    need(check([first],[a])['paired']==1,'original result still required')
    n=0
    for x in ({},{key(1,17):(0,0)},{key(1,19):(0,0)},{key(0,13,node=1):(0,0)},
              {key(1):(5,0)}, {key(1):(0,float('nan'))},{key(1):(0,-1)},
              {key(0,kind='compute'):(0xc0000bba,0)}, {(key(1)+'#1'):(0,0)},
              {**a,key(0,kind='copy'):(0,0)}, RuntimeError('unknown reader error'),
              {**a,key(1,17):(0,35)}, {**a,key(3,17,'compute_0'):(0,.5)},
              {**a,key(2):(0,34.7)},{**a,key(2,17,'cuda'):(0,.6)}):
        n+=rejects(check,[x],[a])
    for x,y in [([a,b],[a,b]),([a,None],[None,a]),([a],[b]),([None],[None])]:
        n+=rejects(check,x,y)
    return n
def proof(mode):
    app,plan=run.fixed(mode)
    need(equivalent(app.capture)==equivalent(run.capture),'guard or launch changed')
    d=(one if mode=='six' else two).simulated()
    z=gzip.compress(encode(d),mtime=0)
    info=app.loads(z,True)
    need(info['gap_ok'] and info['qualification'] is None,'simulated timing')
    join=bp.Join(BIND)
    for i,(_,a,b,u,t) in enumerate(d['pdh_pair']['reads']):
        need((a,b,u)==(2,2,2),'fixture')
        mask=[1,3,2,3][i%4]
        arr=names(mask)
        if mask!=3:arr[key(7,17)]=(0,0.9)
        join.step(arr,arr)
    r=bp.document(d,z,mode,bp.positions(d),join.history)
    early=bp.audit(mode,d,z,r,True)
    n=rejects(bp.audit,mode,d,z,r)
    for bad in [[None,[]],[[1],[0]],[[0,0],[0,0]],[[False],[0]],[[5],[5]],
                [[0,1,2],[0,1,2]],[[1],[1]],[[0],[]],[[0],[0.0]]]:
        copyr=copy.deepcopy(r);copyr['target'][0]=bad
        n+=rejects(bp.audit,mode,d,z,copyr,True)
    for k in r:
        copyr=copy.deepcopy(r);copyr.pop(k)
        n+=rejects(bp.audit,mode,d,z,copyr,True)
    for i in range(5):
        for j in [0,1,2]:
            copyr=copy.deepcopy(r);copyr['checkpoints'][i][j]='x'
            n+=rejects(bp.audit,mode,d,z,copyr,True)
    n+=rejects(bp.audit,mode,d,z,dict(r,capture='0'*64),True)
    n+=rejects(bp.audit,mode,d,z,dict(r,target=r['target'][:-1]),True)
    n+=rejects(bp.audit,mode,d,z,dict(r,kind='observation'),True)
    n+=rejects(bp.audit,mode,d,z,dict(r,runner={}),True)
    n+=rejects(bp.audit,mode,d,z,dict(r,extra=1),True)
    n+=rejects(bp.audit,mode,d,z,dict(r,mode='other'),True)
    checked=dict(rows=len(d['rows']),pairs=early,negative=n,words=info['observed_words'])
    return checked,dict(simulated=True,data=base64.b64encode(z).decode('ascii'),report=info,proof=r)
def main():
    need(sys.argv[1:]in ([],['--pipe']),'mode')
    small,bad=groups()
    control=dict(graph=small,poisoned=bad,reader_rejects=exercise())
    data=[]
    for tag in ('six','mosaic'):
        checked,q=proof(tag);control[tag]=checked;data.append(q)
    if sys.argv[1:]:print(encode(dict(summary=control,cases=data)).decode('ascii'))
    else:print(encode(control).decode('ascii'))
if __name__=='__main__':main()
