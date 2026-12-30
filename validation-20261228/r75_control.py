"""Reconstruct monitoring and matched controls using the published R75 rows only."""
import json, sys
from pathlib import Path
from collections import Counter, defaultdict
from fractions import Fraction

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path.insert(0, str(HERE))
import schedule_effect as r75

PAIRS = ('t2/u2', 'b2/s2', 't4/u4', 'b4/s4', 'd2/p2', 'q0/aa')
FIELDS = ('event_ns', 'wall_ns', 'with_checks_ns', 'poll_ns', 'outside_poll_ns')
SLOW = 127_000_000

def expect(ok, reason):
    if not ok:
        raise ValueError(reason)

def overlap(x, y, a, b):
    return max(x, a) <= min(y, b)

def rows_with_guards(trace):
    points, polls = trace['checkpoints'], trace['samples']
    queries, retries = trace['paired_queries'], trace['rechecks']
    rows = trace['rows'][24:]
    expect((len(points),len(polls),len(queries),len(retries),len(rows)) == (1215,312,317,5,576),'size')
    expect([k for _, k in points if k != -1] == list(range(len(polls))), 'checkpoint indices')
    expect(all(a[0] < b[0] for a,b in zip(points,points[1:])), 'checkpoint order')
    by_index = {v[0]:v for v in retries}
    expect(len(by_index)==5, 'unique rechecks')
    calls = defaultdict(list)
    for q in queries:
        calls[q[0]].append(q)
    prev = -1
    for i,s in enumerate(polls):
        x,y = s['start_ns'], s['sample_ns']
        expect(prev<x<=s['e0_ns']<=s['e1_ns']<=y, 'poll order')
        prev = y
        expect(len(calls[i])==1+int(i in by_index), 'poll query count')
        expect(all(x <= q[2] <= q[3] <= q[4] <= q[5] <= y for q in calls[i]), 'query enclosure')
        if i in by_index:
            k, delay, mask, first, last = by_index[i]
            expect(k==i and s['retry_bad']==mask>0 and x==first['census0_ns'] and
                   x<=first['census1_ns']<=first['power0_ns']<=first['power1_ns'] and
                   first['power1_ns']+delay<=last['census0_ns'] and 0 < delay < y-x and
                   last['census0_ns']<=last['census1_ns']<=last['power0_ns']<=last['power1_ns']<=y, 'nested retry')
        else:
            expect(s['retry_bad']==0, 'missing retry')
    expect(all(k==-1 or polls[k]['start_ns']==t for t,k in points),'poll pointer')
    out, assigned, retry_rows = [], [], []
    for i, v in enumerate(rows):
        a,b,c,d = [v[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        expect((i==0 or rows[i-1]['checked_ns']<=a) and a<b<c<d and
               c-b==v['wall_ns']>=v['event_ns']>0 and d-a==v['with_checks_ns'], 'clock')
        expect(v['phase']=='measure' and (v['side'], v['pos'])==divmod(i,144) and
               v['errors']==0 and v['boundaries'] and v['words']==16_711_680 and v['count']==4,'scored')
        checkpoints = [(t,k) for t,k in points if a<=t<=d]
        expect(len(checkpoints)==2 and a<=checkpoints[0][0]<b and c<checkpoints[1][0]<=d and
               checkpoints[0][1]==-1, 'two calls')
        k = checkpoints[1][1]
        overlap_ids = [j for j,s in enumerate(polls) if overlap(a,d,s['start_ns'],s['sample_ns'])]
        expect(overlap_ids==([] if k==-1 else [k]), 'poll allocation')
        duration=0
        if k!=-1:
            s=polls[k]
            expect(c<s['start_ns']<s['sample_ns']<d,'post compute only')
            duration=s['sample_ns']-s['start_ns']
            assigned.append(k)
            if k in by_index:
                retry_rows.append([i,v['tag'],by_index[k][1],duration])
        expect(0<=duration<d-a-(c-b), 'nested length')
        out.append(dict(v, poll_ns=duration, outside_poll_ns=d-a-duration))
    expect(assigned==list(range(19,310)) and len(retry_rows)==5,'scored range')
    return out, retry_rows

def unit(rows, label):
    a,b=label.split('/')
    A=[w[a] for w in rows]
    B=[w[b] for w in rows]
    bins=defaultdict(list)
    for i,v in enumerate(A):
        bins[v['side'],v['index']].append(i)
    expect(len(bins)==24 and all(len(v)==2 for v in bins.values()), 'repeats')
    def moment(L):
        return [sum(v[key] for v in L) for key in FIELDS]+[sum(v['poll_ns']>0 for v in L),sum(v['wall_ns']>SLOW for v in L)]
    x,y=moment(A),moment(B)
    paired = {}
    for key in FIELDS[:2]:
        def compare(i,j):
            p,q = A[i][key],B[j][key]
            return (int(p<q),int(p==q),int(p>SLOW and q>SLOW))
        def two(i,j):
            return [tuple(x+y for x,y in zip(compare(i,r),compare(j,s))) for r,s in ((i,j),(j,i))]
        choices = [two(*g) for g in bins.values()]
        def sum_of(f):
            return [sum(f(p[k],q[k]) for p,q in choices) for k in range(3)]
        total_a=sum(v[key] for v in A)
        total_b=sum(v[key] for v in B)
        def remove(g):
            return [total_a-sum(A[i][key] for i in g),total_b-sum(B[i][key] for i in g)]
        reduced=[remove(g) for g in bins.values()]
        reduced.sort(key=lambda z:Fraction(z[1],z[0]))
        paired[key]=dict(direct=sum_of(lambda p,q:p),low=sum_of(min),high=sum_of(max),
                         omit_low=reduced[0],omit_high=reduced[-1])
    return dict(totals=[x,y],timings=paired)

def generate(trace,review):
    expect(trace['complete'] and trace['after_release'] and trace['final_check'] and trace['seen'] and
           review['source']==r75.SOURCE and review['timing_eligible'] and review['scored']==576 and
           review['duration'] is None and review['samples']['active']['measure']==291, 'coverage')
    rows, retries=rows_with_guards(trace)
    series=[]
    for i in range(0,576,12):
        z=rows[i:i+12]
        expect(len({(r['index'],r['side'])for r in z})==1 and
               Counter(v['tag']for v in z)==Counter(r75.LABELS),'matching')
        series.append({v['tag']:v for v in z})
    for tag in r75.LABELS:
        profile=review['scores'][tag]
        expect(all(sum(z[tag][k] for z in series)==profile[k]['ns'] for k in FIELDS[:2]),'replay')
        expect(sum(z[tag]['wall_ns']>SLOW for z in series)==profile['slow'],'slow threshold')
        expect(all((z[tag]['wall_ns']>SLOW)==(z[tag]['event_ns']>SLOW) for z in series),'threshold agreement')
    index,longest=max(enumerate(rows),key=lambda v:v[1]['wall_ns'])
    expect(longest['tag']=='t2', 'source anomaly')
    same = [j for j,t in enumerate(rows) if t['tag'] in ('t2','u2') and
            (t['side'],t['index'])==(longest['side'],longest['index'])]
    expect(len(same)==4, 'case')
    def record(j):
        v=rows[j]
        return [j,v['tag'],v['wall_ns'],v['event_ns']]
    pulses=trace['samples']
    t0=longest['begin_ns']
    before=max(s['sample_ns'] for s in pulses if s['sample_ns']<t0)
    after=min(s['start_ns'] for s in pulses if s['start_ns']>longest['end_ns'])
    return dict(version=1, raw=r75.SOURCE, review=r75.REPORT, slow_ns=SLOW,
        columns=list(FIELDS)+['polls','slow'], counts=['wins','ties','both_slow'],
        query_counts=[len(trace[k]) for k in ('checkpoints','samples','paired_queries','rechecks')],
        case=dict(index=index, side=longest['side'], input=longest['index'], controls=list(map(record,same)),
                  poll_offsets_ns=[before-t0,after-t0]),
        retries=retries, matches={name:unit(series,name) for name in PAIRS})

def load(folder):
    return generate(*r75.extract(folder))

def summary(doc):
    expect(set(doc['matches'])==set(PAIRS) and doc['raw']==r75.SOURCE and doc['review']==r75.REPORT and
           doc['version']==1 and doc['slow_ns']==SLOW and doc['columns']==[*FIELDS,'polls','slow'] and
           doc['counts']==['wins','ties','both_slow'],'schema')
    totals=[row for item in doc['matches'].values() for row in item['totals']]
    expect(len(totals)==12 and all(len(t)==7 and 0<t[0]<=t[1]<t[4]==t[2]-t[3] and 0<t[5]<=48 and
           0<=t[6]<=48 for t in totals),'amounts')
    expect(sum(t[5] for t in totals)==291 and sum(t[6] for t in totals)==88, 'allocation')
    m=doc['matches']['t2/u2']
    a,b=m['totals']
    case=doc['case']
    controls=case['controls']
    expect([t[1]for t in controls]==['t2','u2','t2','u2'] and controls[2][0]==case['index'], 'case order')
    match=m['timings']['wall_ns']
    return dict(total=[sum(z) for z in zip(*totals)],polls=doc['query_counts'][1],
        case=controls,wall_diff=a[1]-b[1],direct=match['direct'],low=match['low'],high=match['high'],
        t2=[a,b],d2=doc['matches']['d2/p2']['totals'])

if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Provide the path to r75.')
    answer=load(sys.argv[1])
    expected=json.loads((HERE/'r75_control.json').read_text('utf8'))
    expect(answer==expected,'published comparison')
    print(json.dumps(summary(answer),separators=(',',':')))
