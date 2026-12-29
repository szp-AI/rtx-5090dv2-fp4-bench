"""Validate all records, then (only for a real 1,800 s device trial) evaluate rate.
Inputs: RESULT_DIRECTORY, then expected manifest directories in their recorded order.
Runs offline with the Python standard library.
"""
from pathlib import Path
import argparse,sys,re,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import stream_meter,client_watch,pdh_pair,policy_meter,pdh_spacing
PLAN_DIGEST='026b48198432649d820859fcbca4f4bd1d1a1bf397c47959773ce3c47bddd170'

def guarded_end(d,k):
    start,index=d['checkpoints'][k]
    need(number(start) and (type(index) is int and -1<=index<len(d['samples'])),'checkpoint')
    return start if index<0 else d['samples'][index]['sample_ns']

def fifo(rows,monitor=None):
    """One producer collects after reaching FLIGHT and drains only after all submissions."""
    n=len(rows)
    for j,r in enumerate(rows):
        future=j+FLIGHT
        # The previous item is compared before a second collect can start.
        need(not j or rows[j-1][5]<=r[4],'overlapping host collection')
        need(rows[min(n,future)-1][3]<=r[4],'receipt before required submissions')
        if future<n:
            need(r[5]<=rows[future][0],'comparison after next submission')
            if monitor is not None:
                need(monitor['origin_ns']+r[4]>=guarded_end(monitor,19+future),'receipt inside guard')

def ordered_streams(rows):
    """Earliest feasible event endpoints (ps). Precondition: rows_ok passed.
    Downloads are queued on one stream. w is NOT the time spent copying:
    it also includes possible waiting after the compute completion event.
    """
    upload=finish=received=0
    for r in rows:
        u,v,w=r[7:]
        upload=max(upload,r[1]*1000)+least_ps(u)
        # If the previous return runs late, this compute end may have to
        # slide forward to accommodate the upper bound on its read interval.
        finish=max(max(finish,upload)+least_ps(v),received-(w*1001+2_000_000))
        received=max(received,finish+least_ps(w))
        need(received<=(r[4]+1_000_000)*1000,'download stream order')

def controls_fit(d,n,nt):
    regs=read(root/'stream_plan.json')['arms'][d['contract']['tag']]['reg']
    need(number(d['capacity']) and 0<d['capacity']<=32 and 0<nt*d['capacity']<=1536 and
         0<regs<=255 and nt*d['capacity']*regs<=65536,'capacity exceeds SM resources')
    ctrl=d['controls']
    need(len({tuple(t['input_sha256']) for t in ctrl['samples']})==9,'duplicate control input')
    need(all(type(s) is str and re.fullmatch(r'[1-9][0-9]{18,19}',s) and
             2**63<=int(s)<2**64 for s in ctrl['seeds']),'control seed')
    for key,base in (('before',13),('after',20+n)):
        for k,row in enumerate(d[key],base):
            span=d['checkpoints'][k+1][0]-guarded_end(d,k)
            need(span>0 and least_ps(row[4])<=(span+1_000_000)*1000,'control outside guards')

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
def validate(d,rows,raw,folders,verify_source=True):
    need(d['format']=='dv2-contiguous-1' and d['complete'] is True and 'exception_type' not in d,'incomplete')
    need(d['mode'] in ('host','pilot','duration') and (d['mode']!='host') is d['attempted_gpu'],'device flag')
    need((d['columns'],d['lanes'],d['rule'],d['fixture'],d['ring'],d['flight'])==(COLUMNS,LANES,RULE,MODE,RING,FLIGHT),'contract')
    if verify_source:
        legacy_entry=d['sources']['stream_run.py']=='58f794673abf8a30a03be6a4e77efa496ae1bfe9db0077563f2a6fba514a01a9'
        second=d['sources']['stream_run.py']=='45a973f383e9bca9026b2761355698ad1782a33d00f2f7ae292fdae6a98fbb0d'
        fourth=d['sources']['stream_run.py']=='ec47aa84b34c2f3c60c8bc4dd20e0b133798fd720266c62a6d760d4b7f22e80e'
        third=d['sources']['stream_run.py']=='5606c992adb69bb2f020ae79fa803b9ed3dfd8a4dd9d4c9a7b13ec5b727d6df0'
        expected={'stream_protocol.py','stream_device.py','stream_run.py','fp4_registry.py','fp4_choices.py'}
        if legacy_entry:
            trusted={'host':'61efcc2285fb68ea70953e937ccae9c3194a669b6e4daa76fb44793218149369',
                     'pilot':'597d4a56f28001593cb14a0239db48483a62eb9e051aede891ee3622e1a95d4e'}
            need(trusted.get(d['mode'])==sha(encode(d)),'unknown legacy trial')
        elif d['mode']!='host':
            expected.add('client_watch.py')
            client_watch.audit(d)
            if second:
                need(d['mode']=='pilot' and sha(encode(d))=='59804845395f86f7b3bbe35bd54fb2ca2c2dbf21a285889dc9df418a0d259cd8','unknown v2 pilot')
            else:
                expected.update(['pdh_pair.py','precheck.py'])
                pdh_pair.audit(d)
                if third:
                    need(d['mode']=='pilot' and sha(encode(d))=='d109da9b26eeb670649ba962aead0ac27716afa31b62f3178d386baf416304a6','unknown v3 pilot')
                else:
                    expected.update(policy_meter.FILES)
                    need('unreadable' not in d,'unreadable engine')
                    policy_meter.audit(d)
                    if fourth:
                        need(d['mode']=='pilot' and sha(encode(d))=='796051a88cd928e7de48a4ed4c4c889fadf9550b9e1693abcbdac490187d7486','unknown v4 pilot')
                    else:
                        expected.add('pdh_spacing.py')
                        pdh_spacing.audit(d)
        else:need(not fourth and not second and not third,'unexpected old host')
        need(set(d['sources'])==expected,'source list')
        for file,digest in d['sources'].items():
            source='stream_entry_v1.txt' if legacy_entry and file=='stream_run.py' else file
            if second and file=='stream_run.py':source='stream_entry_v2.txt'
            if third and file=='stream_run.py':source='stream_entry_v3.txt'
            if fourth and file=='stream_run.py':source='stream_entry_v4.txt'
            # The old CPU transport protocol belongs to a single immutable rehearsal.
            if file=='stream_protocol.py' and digest=='bb60b1f6ee5c6b8955e02e80b1dfa157ba25af164ebe75295c42ee00d6bbb006':
                need(d['mode']=='host' and sha(encode(d))=='61efcc2285fb68ea70953e937ccae9c3194a669b6e4daa76fb44793218149369','obsolete protocol for device')
                source='host_protocol_v1.txt'
            need(sha((root/source).read_bytes())==digest,'source mismatch '+file)
    n=d['shots_saved']
    need(number(n) and n==len(rows) and sha(encode(rows))==d['times_sha256'] and sha(raw)==d['receipts_sha256'],'data binding')
    tag=d['contract']['tag'];image=d['contract']['image']
    need(d['contract']==image_contract(tag,image),'contract image')
    raw_plan=(root/'stream_plan.json').read_bytes()
    need(sha(raw_plan)==PLAN_DIGEST,'plan identity')
    pinned=json.loads(raw_plan)
    need(pinned['arms'][tag]['image']==image,'image absent from plan')
    if d['mode']=='duration':
        need([q['lock']['manifest'] for q in d['epochs']]==pinned['main_manifests'],'pre-committed manifests')
    info,leaves,roots=locks(folders,d['contract'],d['mode'])
    need(info==d['epochs'] and d['negative_controls']==13*len(info),'expected roots')
    need((len(info)==2 and n<=d['limit']==2*EPOCH) if d['mode']=='duration' else (n==d['limit']<=(EPOCH if d['mode']=='host' else 4096)),'shot count')
    receipts_ok(raw,info,leaves,roots,n)
    score=summary(rows,d['mode'],d['elapsed_ns'])
    fifo(rows,None if d['mode']=='host' else d)
    need(encode(score)==encode(d['score']),'summary')
    need(number(d['before_join_ns']) and number(d['after_join_ns']) and
         rows[-1][6]<=d['before_join_ns']<=d['after_join_ns']<=d['elapsed_ns'],'joined readers')
    result=dict(artifact=sha(encode(d)),tag=tag,rate=score,validated=True,device_pass=None)
    if d['mode']=='host':
        need(not any(x in d for x in ('capacity','samples','checkpoints','before','after','controls')),'host/device conflation')
        return result
    need(number(d['capacity']) and 1<=d['capacity']<=32,'active blocks')
    need(len(d['before'])==len(d['after'])==5,'guards')
    inputs(d,d['before']+d['after'])
    region=stream_meter.stream(d,rows)
    ordered_streams(rows)
    controls_fit(d,n,pinned['arms'][tag]['nt'])
    result.update(telemetry=region,capacity=d['capacity'],control_words=10*WORDS)
    if d['mode']=='duration':
        need(d['elapsed_ns']>=DURATION and region['n']>2,'duration')
        # Evidence of a limit setting at sampled times, not a hard external watt guarantee.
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
