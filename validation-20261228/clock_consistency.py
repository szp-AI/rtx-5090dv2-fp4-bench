"""Test whether four relative counter samples fit one clock offset.

For reading i, there must be a host time t_i inside the measured call [a_i,b_i].
With one unknown offset z, device timestamp u_i in nanoseconds, and budget e,
also require z+u_i <= t_i <= z+u_i+e. A cumulative duration c_i cannot grow
by more than the elapsed time. Source data use relative times only.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stream_protocol import need,number
LIMIT=1_000_000
def fit(windows,us,ns):
    need(len(windows)==len(us)==len(ns)==4 and us[0]==ns[0]==0 and
        all(number(t) and t<2**52 for t in ns+[x*1000 for x in us]) and
        us==sorted(us) and ns==sorted(ns),'counter sequence')
    need(all(number(a) and number(b) and a<=b for a,b in windows) and
         all(x[1]<=y[0] for x,y in zip(windows,windows[1:])),'host bounds')
    u=[t*1000 for t in us]
    # At i, propagate the lower bounds of all earlier readings j, including
    # j=i, by c_i-c_j. They must fit both upper bounds at i simultaneously.
    floor=[];ceiling=[];rate=[];host=[]
    for i,(_,b) in enumerate(windows):
        for j in range(i+1):
            d=ns[i]-ns[j];a=windows[j][0]
            host.append(a+d-b)
            rate.append(u[j]+d-u[i])
            floor.append(a+d-u[i])
            ceiling.append(b-u[j]-d)
    excess=max(0,max(host))
    e=max(max(rate),max(floor)-min(ceiling))
    return dict(host_excess_ns=excess,reference_excess_ns=max(rate),
                least_slack_ns=None if excess else e,compatible=not excess and e<=LIMIT)
def tighten(raw,report):
    q=raw['clock_events']
    fits={}
    for name,item in report['fields'].items():
        if item['state']!='reported':fits[name]=None;continue
        row=q['values'][name]
        test=fit(q['times'],row['us'],row['ns'])
        fits[name]=test
        if not test['compatible']:report['fields'][name]={'state':'inconsistent'}
    report['alignment']=fits
    return report
def check(report):
    need(set(report['alignment'])==set(report['fields']),'clock alignment')
    for k,test in report['alignment'].items():
        ok=report['fields'][k]['state']=='reported'
        if test is None:need(not ok,'missing alignment');continue
        h,r,e=test['host_excess_ns'],test['reference_excess_ns'],test['least_slack_ns']
        need(number(h) and number(r) and ((h and e is None) or (not h and number(e) and r<=e))
             and test['compatible'] is ok and ok==(h==0 and e<=LIMIT),'joint alignment')
    return True

