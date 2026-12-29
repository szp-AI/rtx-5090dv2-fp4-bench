"""Validate all records, then (only for a real 1,800 s device trial) evaluate rate.
Inputs: RESULT_DIRECTORY, then expected manifest directories in their recorded order.
Runs offline with the Python standard library.
"""
from pathlib import Path
import argparse,sys,re,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import stream_meter
BASE_PIN='026b48198432649d820859fcbca4f4bd1d1a1bf397c47959773ce3c47bddd170'
SIX_PIN='0bb79700c12b4afc6b6adc2525ed96f198947fe25f64296bf332fbdeede53f58'
def plan(six=False):
    path=root.parent/'six'/'stream.json' if six else root/'stream_plan.json'
    raw=path.read_bytes()
    need(sha(raw)==(SIX_PIN if six else BASE_PIN),'unrecognized plan')
    return json.loads(raw)

def serial(rows):
    # Upload and compute streams are individually serial. Each event triplet
    # must fit from encoding to host receipt, with uploads preceding compute.
    # Download is measured from compute completion, and its intervals may overlap.
    up=kernel=0
    for i,r in enumerate(rows):
        up=max(up,101*r[1])+100*r[7]
        kernel=max(kernel,up)+100*r[8]
        need(kernel+100*r[9]<=101*r[4]+100_000_000,'serial timeline at row '+str(i))

def ordered_downloads(rows, relaxed=False):
    """Earliest feasible completion in 0.01 ns. Keep state across all batches.

    The return event starts at the compute stop. Only its endpoint has
    FIFO order on the download stream. Never sum the return durations.
    """
    release = compute = returned = 0
    for i, row in enumerate(rows):
        stage, core, span = (100*x for x in row[7:10])
        upper = span
        if relaxed:
            upper += row[9] + 100_000_000
            stage, core, span = (max(0, 99*x - 100_000_000) for x in row[7:10])
        release = max(release, 101*row[1]) + stage
        earliest = max(release, compute) + core
        # A short return span can force this kernel to finish later.
        compute = max(earliest, returned - upper)
        returned = max(returned, compute + span)
        if returned > 101*row[4] + 100_000_000:
            return i
    return None


def require_ordered_downloads(rows):
    conflict = ordered_downloads(rows)
    if conflict is not None:
        other = ordered_downloads(rows, relaxed=True)
        note = 'relaxed feasible' if other is None else 'relaxed row '+str(other)
        raise ValueError('download order at row '+str(conflict)+', '+note)


def retirement(rows,doc=None):
    """Check when the single producer can collect a completed transfer."""
    n=len(rows)
    for j,row in enumerate(rows):
        # The queue is drained only after the final reference is ready.
        # Otherwise collection follows guard() for submission j+FLIGHT.
        k=j+FLIGHT
        earliest=rows[min(k,n)-1][3]
        if j:
            earliest=max(earliest,rows[j-1][5])
        if doc is not None and k<n:
            stamp,i=doc['checkpoints'][19+k]
            end=doc['samples'][i]['sample_ns'] if i>=0 else stamp
            earliest=max(earliest,end-doc['origin_ns'])
        need(row[4]>=earliest,'premature FIFO receive at row '+str(j))

def control_timing(d,n):
    """Bound each synchronous control using adjacent host checkpoints."""
    need(number(n) and len(d['checkpoints'])==n+27, 'control checkpoint count')
    for first,group in ((13,d['before']), (20+n,d['after'])):
        need(len(group)==5, 'control count')
        for pos,row in enumerate(group,first):
            stamp,k=d['checkpoints'][pos]
            need(k==-1 or number(k) and k<len(d['samples']), 'control sample')
            begin=stamp if k==-1 else d['samples'][k]['sample_ns']
            end=d['checkpoints'][pos+1][0]
            event=row[4]
            need(all(number(x) for x in (stamp,begin,end,event)) and
                 stamp<=begin<end and 0<event<NS and
                 100*event<=101*(end-begin)+100_000_000, 'control event outside guards')


def control_identity(d,arm):
    # Match the producer's own upper bound. A theoretical plan capacity
    # is not a measurement of the number of concurrent blocks.
    need(number(d['capacity']) and 0<d['capacity']*arm['nt']<=1536, 'capacity geometry')
    c=d['controls']
    need(len({tuple(x['input_sha256']) for x in c['samples']})==9, 'control input reuse')
    if d['format']=='dv2-contiguous-1':
        need(all(type(s) is str and re.fullmatch(r'[1-9][0-9]{18,19}',s) and
                 2**63<=int(s)<2**64 for s in c['seeds']), 'control seed')


def power(d,n):
    a,b=(d['checkpoints'][i][1] for i in (18,19+n))
    p=d['samples']
    need(0<=a<b<len(p) and p[b]['delta_mJ']>p[a]['delta_mJ'] and
         any(s['W']>0 for s in p[a+1:b]),'no in-window power evidence')

def covered(intervals,elapsed,width):
    """Sorted complete witnesses. Cover all real starts of a closed window."""
    reach=0
    for left,right in intervals:
        # This witness works for starts in [right-width, left].
        if right-width>reach:return False
        reach=left
        if reach>=elapsed-width:return True
    return False

def progress(d,n):
    """After stream_meter.stream. Ignore both forced boundary samples for liveness."""
    first,last=(d['checkpoints'][k][1] for k in (18,19+n))
    block=d['samples'][first:last+1]
    origin=d['origin_ns']
    elapsed=d['elapsed_ns']
    # As in the validation branch, bound the separation of actual reads,
    # not just successive entries to guard(). Include the closing tail.
    bound=max(origin+elapsed-block[-1]['start_ns'],
              max(y['sample_ns']-x['start_ns'] for x,y in zip(block,block[1:])))
    need(bound<=NS,'unresolved monitor interval')
    inside=block[1:-1]
    need(len(inside)>=2 and origin<=inside[0]['start_ns'] and
         inside[-1]['sample_ns']<=origin+d['before_join_ns'],'interior readings')
    width=min(elapsed,60*NS)
    watts=[(s['start_ns']-origin,s['sample_ns']-origin) for s in inside if s['W']>0]
    increments=[(a['start_ns']-origin,b['sample_ns']-origin)
                for a,b in zip(inside,inside[1:]) if a['delta_mJ']<b['delta_mJ']]
    need(covered(watts,elapsed,width),'missing interior power coverage')
    need(covered(increments,elapsed,width),'missing interior energy progress')
    return dict(max_gap_ns=bound,positive_reads=len(watts),energy_steps=len(increments),
                interior_energy_mJ=inside[-1]['delta_mJ']-inside[0]['delta_mJ'])

def inputs(d,order):
    c=d['controls']
    need(c['device_run'] is False and len(c['samples'])==len(set(c['seeds']))==len(c['seeds'])==9,'control data')
    need([x[0] for x in order]==[0,1,2,3,4,5,6,7,8,0],'control order')
    need(len({x['output_sha256'] for x in c['samples']})==9,'control reuse')
    for j,rounds,hx,hy,elapsed in order:
        v=c['samples'][j]
        need(number(j) and number(rounds) and v['rounds']==rounds==(1 if j==0 else 32768),'control rounds')
        need(len(hx)==2 and all(re.fullmatch('[0-9a-f]{64}',x) for x in [*hx,hy]),'digest')
        need(hx==v['input_sha256'] and hy==v['output_sha256'] and v['words']==WORDS and
             type(v['errors']) is int and v['errors']==0 and number(elapsed) and 0<elapsed<NS,'control validation')

def resident_sources():
    names=['validation-20261228/'+name for name in (
        'stream_device.py','stream_run.py','stream_protocol.py','stream_review.py','stream_meter.py',
        'stream_plan.json','stream_exact.cjs','fp4_registry.py','fp4_choices.py')]
    names.extend(['occupancy/residency.py','occupancy/resident_stream.py'])
    return {name:sha((root.parent/name).read_bytes()) for name in names}

def resident_record(d,pinned):
    c=d['contract']
    size=c['shared_bytes']
    need(number(size) and size in (0,14336,29696),'unregistered reservation')
    blocks=3 if size==29696 else 6
    expected=dict(tag='c8x64',image=pinned['arms']['c8x64']['image'],shared_bytes=size,blocks=blocks)
    need(encode(c)==encode(expected),'capacity contract')
    current=resident_sources()
    # The previous public revision used the same producer and queue. Always
    # apply the new checks, including when replaying that exact source set.
    previous=dict(current)
    previous['validation-20261228/stream_review.py']='8b97a09e4dc1fe5bf56f4874c3191226ddceef220e987eaaa2e548236421f3f0'
    previous['validation-20261228/stream_exact.cjs']='a81c1f4b84081a253b0ed37c7f1989e0cbca51475d66761e50a88ce296a8c482'
    previous['occupancy/residency.py']='cd27ac5dacd8328431e471644cc11c8807e59d382c59d903846db94f41efd5c6'
    # Only accept complete source tuples used by published revisions.
    guards=dict(current)
    guards['validation-20261228/stream_review.py']='ecc583356a8227c223f275861cc43e6f08ccb46c2d346bdcce11e2eeb7444ba7'
    guards['validation-20261228/stream_exact.cjs']='3c9b792244d64072dc0d75e678820ddc87fbe67a2aec54a073f90217f2c7b163'
    guards['occupancy/residency.py']='90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c'
    balanced=dict(guards)
    balanced['occupancy/residency.py']='650ff35f0697e970ca7f8b920259860daf80272f8e9914ca30466ef65934d401'
    before_fifo=dict(current)
    before_fifo['validation-20261228/stream_review.py']='54f1c21dade725c81dbb56f3fd5a95edfe7a91b1e7016c15e753327ec6daef9a'
    before_fifo['validation-20261228/stream_exact.cjs']='d19905d944ffc9a8d832ec483bd887becf1de9ce80d57e947143e6dba502db7a'
    prior=dict(current)
    prior['validation-20261228/stream_review.py']='5285415e2aec0b1c8293a45aa51e80db5de21673c97922f6f08eba8e4b93e0b1'
    prior['validation-20261228/stream_exact.cjs']='8aa3b1533ca8fe0220b16e011b7ca8a9b56ac2a40fe220536e0f305ca7bfe5c6'
    need(d['plan']==BASE_PIN and d['sources'] in (current,before_fifo,prior,guards,balanced,previous),'residency sources')
    need(encode([{k:e[k] for k in ('plan','lock')} for e in d['epochs']])==
         encode(pinned['input_controls']),'residency manifests')
    if d['mode']=='host':
        need(not any(k in d for k in ('launches','capacity','screen_file','pilot_artifact')),'CPU provenance')
        return
    need(sha(encode(d['controls']))=='289bf1798cf096d4e511cf4ac2c59c50d0e9c9433a5d43b0de76bd45c6733b4a',
         'R61 controls')
    launches=dict(shared_bytes=size,blocks=blocks,calls=d['shots_saved']+10,layout_calls=2)
    need(d['capacity']==blocks and encode(d['launches'])==encode(launches),'reservation or launch count')
    need(re.fullmatch('[a-f0-9]{64}',d['screen_file']),'screen reference')
    if d['mode']=='duration':
        need(re.fullmatch('[a-f0-9]{64}',d['pilot_artifact']),'pilot reference')

def validate(d,rows,raw,folders,verify_source=True):
    six=d['format']=='dv2-six-1'
    resident=d['format']=='dv2-residency-1'
    need((resident or six or d['format']=='dv2-contiguous-1') and d['complete'] is True and
         'exception_type' not in d and 'synthetic' not in d,'incomplete or synthetic')
    pinned=plan(six)
    need(d['mode'] in ('host','pilot','duration') and (d['mode']!='host') is d['attempted_gpu'],'device flag')
    need((d['columns'],d['lanes'],d['rule'],d['fixture'],d['ring'],d['flight'])==(COLUMNS,LANES,RULE,MODE,RING,FLIGHT),'contract')
    if resident:
        resident_record(d,pinned)
    elif six:
        need(d['plan']==SIX_PIN and d['sources']==pinned['sources'],'six source table')
        for f,digest in pinned['sources'].items():
            need(sha((root.parent/f).read_bytes())==digest,'six source mismatch '+f)
        if d['mode']!='host':
            need(encode(d['controls'])==encode(pinned['controls']) and d['capacity']==4,'six controls or capacity')
            need(re.fullmatch('[a-f0-9]{64}',d['screen_file']),'screen reference')
            if d['mode']=='duration':
                need(re.fullmatch('[a-f0-9]{64}',d['pilot_artifact']),'pilot reference')
        need(encode([{k:e[k] for k in ('plan','lock')} for e in d['epochs']])==
             encode(plan()['input_controls']),'unrecognized input revision')
    elif verify_source:
        need(set(d['sources'])=={'stream_protocol.py','stream_device.py','stream_run.py','fp4_registry.py','fp4_choices.py'},'source list')
        for file,digest in d['sources'].items():need(sha((root/file).read_bytes())==digest,'source mismatch '+file)
    n=d['shots_saved']
    need(number(n) and n==len(rows) and sha(encode(rows))==d['times_sha256'] and sha(raw)==d['receipts_sha256'],'data binding')
    tag=d['contract']['tag'];image=d['contract']['image']
    if not resident:
        need(d['contract']==image_contract(tag,image) and 'launches' not in d,'contract image')
        if tag=='c8x64' and d['mode']!='host':
            need(d['capacity']==pinned['arms'][tag]['blocks'],'legacy c8x64 capacity')
    need(pinned['arms'][tag]['image']==image,'image absent from plan')
    if resident or six or d['mode']=='duration':
        need([q['lock']['manifest'] for q in d['epochs']]==pinned['main_manifests'],'pre-committed manifests')
    info,leaves,roots=locks(folders,d['contract'],d['mode'])
    need(info==d['epochs'] and d['negative_controls']==13*len(info),'expected roots')
    need((len(info)==2 and n<=d['limit']==2*EPOCH) if d['mode']=='duration' else (n==d['limit']<=(EPOCH if d['mode']=='host' else 4096)),'shot count')
    receipts_ok(raw,info,leaves,roots,n)
    score=summary(rows,d['mode'],d['elapsed_ns'])
    need(encode(score)==encode(d['score']),'summary')
    need(number(d['before_join_ns']) and number(d['after_join_ns']) and
         rows[-1][6]<=d['before_join_ns']<=d['after_join_ns']<=d['elapsed_ns'],'joined readers')
    result=dict(artifact=sha(encode(d)),tag=tag,rate=score,validated=True,device_pass=None)
    if d['mode']=='host':
        need(not any(x in d for x in ('capacity','samples','checkpoints','before','after','controls')),'host/device conflation')
        retirement(rows)
        return result
    need(number(d['capacity']) and 1<=d['capacity']<=32,'active blocks')
    need(len(d['before'])==len(d['after'])==5,'guards')
    inputs(d,d['before']+d['after'])
    control_identity(d,pinned['arms'][tag])
    region=stream_meter.stream(d,rows)
    control_timing(d,n)
    retirement(rows,d)
    serial(rows)
    require_ordered_downloads(rows)
    if d['mode']=='duration' or six or resident:
        power(d,len(rows))
        region['entry_gap_ns']=region['max_gap_ns']
        region.update(progress(d,n))
    result.update(telemetry=region,capacity=d['capacity'],control_words=10*WORDS)
    if d['mode']=='duration':
        need(d['elapsed_ns']>=DURATION and region['n']>2,'duration')
        # Evidence of a limit setting at sampled times, not a hard external watt guarantee.
        if six or resident:
            result['needs_screen_and_pilot']=True
        else:
            result['device_pass']=bool(threshold(n,d['elapsed_ns']) and region['max_gap_ns']<=NS)
    return result
def review(folder,locks,verify_source=True):
    data=read(folder/'run.json.gz')
    rows=read(folder/'times.json.gz')
    blob=(folder/'receipts.bin').read_bytes()
    return validate(data,rows,blob,locks,verify_source)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('result',type=Path);a.add_argument('folders',nargs='+',type=Path)
    args=a.parse_args()
    r=review(args.result,args.folders)
    print(json.dumps(r,indent=2))
if __name__=='__main__':main()
