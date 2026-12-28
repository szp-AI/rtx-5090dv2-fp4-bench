"""Faults and order effects using in-memory synthetic timers only."""
from pathlib import Path
import sys,copy,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review,balance as b,paired_device as dd,test_policy as mock
from protocol import need,sha
def build(mode=0):
    primary=review.frozen();proof=b.frozen(primary)
    def original(a,n,s,t):
        if a=='screen' and t=='c8x128':return 30_000_000
        return 31_000_000
    first=mock.synthetic(primary,original)
    mock.inject_retry(first)
    pick=first['winner'];link=sha(b'mock in memory')
    doc=dict(input_contract=b.TOKEN,screen_sha256=link,pick=pick,rows=[],complete=True,seen=True,
         final_check=True,after_release=True,code={k:sha((b.root/k).read_bytes()) for k in b.CODE},
         device_capacity={k:first['device_capacity'][k] for k in ('q0',pick)},
         samples=copy.deepcopy(first['samples'][:13]),checkpoints=copy.deepcopy(first['checkpoints'][:13]),rechecks=[])
    prev=None;k=-1
    def timing(phase,n,side,tag):
        nonlocal prev,k
        again=prev==(n,tag)
        prev=n,tag
        k+=1
        cost=31_000_000
        if again:cost+=2_250_000
        if mode==1 and tag==pick:cost-=1_500_000
        if mode==2:cost+=(k-2)%5*400_000
        if mode==3 and tag==pick and side==0:cost-=1_500_000
        return cost
    dd.second_protocol(proof,mock.Script(timing),doc)
    m=doc['samples']
    def check(t,force=False):
        if not force and t-m[-1]['start_ns']<205000000:idx=-1
        else:
            idx=len(m)
            m.append(dict(m[12],start_ns=t,e0_ns=t,e1_ns=t+100,sample_ns=t+500,delta_mJ=(t-10**9)*399//10**6))
        doc['checkpoints'].append([t,idx])
    for r in doc['rows']:
        check(r['include_start']+5000);check(r['end_ns']+10_000)
    stop=doc['rows'][-1]['checked_ns']
    check(stop+1_000_000,True);check(stop+10_000_000,True)
    mock.inject_retry(doc)
    doc['end_ns']=stop+200_000_000
    return primary,first,link,proof,doc
def main():
    n=0
    for mode in range(4):
        args=build(mode);v=b.validate(*args);z=v['summary'];d=args[-1]
        need(z['signal']==(mode in (1,3)) and z['all_directions']==(mode==1),'signal')
        need(z['launches']==322 and z['scored_launches']==256 and
             v['coverage']['checkpoints']==179 and v['coverage']['peak_software']==432.25,'full scope')
        if mode in (0,2):
            for timer in z['timers'].values():
                for rec in timer:
                    need(rec['all']['ratio']==rec['repeated']['ratio']==rec['switched']['ratio']==1,'no artificial gain')
                    need(all(q['ratio']==1 for q in rec['positions']),'position')
        if not mode:
            for i in range(82):
                w=copy.deepcopy(d)
                w['rows'][i]['side']=1-w['rows'][i]['side']
                n+=mock.invalid(b.validate,*args[:-1],w)
            for bad in ['words','pre','repeat','link','time','score','missing','gap','counts','labels','capacity','selection']:
                w=copy.deepcopy(d)
                if bad=='words':w['rows'][5]['words']+=1
                elif bad=='pre':w['rows'][2]['tag']='bad'
                elif bad=='repeat':w['rows'][3]['label']='bad'
                elif bad=='link':w['screen_sha256']=''
                elif bad=='time':w['rows'][70]['event_ns']=-1
                elif bad=='score':w['summary']['signal']=True
                elif bad=='missing':w['checkpoints'].pop(35)
                elif bad=='gap':w['samples']=w['samples'][:13]+w['samples'][-2:]
                elif bad=='counts':w['rechecks'][0][4]['new_mixed']=0
                elif bad=='labels':w['rows'].reverse()
                elif bad=='capacity':w['device_capacity']['q0']=0
                else:w['pick']='q0'
                n+=mock.invalid(b.validate,*args[:-1],w)
    need(n==94,'corruptions')
    for pick in args[0]['arms']:
        if pick!='q0':
            need(all(q['ratio']>1.02244 for q in b.old_control(args[0],pick)),'old example')
    print(json.dumps(dict(device_run=False,order_controls=4,rejected=n,first_order_balanced=True)))
if __name__=='__main__':main()
