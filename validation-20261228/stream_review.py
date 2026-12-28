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
        need(set(d['sources'])=={'stream_protocol.py','stream_device.py','stream_run.py','fp4_registry.py','fp4_choices.py'},'source list')
        for file,digest in d['sources'].items():
            source=file
            # V1 is only for one historical, immutable CPU-only rehearsal.
            if file=='stream_protocol.py' and digest=='bb60b1f6ee5c6b8955e02e80b1dfa157ba25af164ebe75295c42ee00d6bbb006':
                need(d['mode']=='host' and sha(encode(d))=='61efcc2285fb68ea70953e937ccae9c3194a669b6e4daa76fb44793218149369','obsolete protocol for device')
                source='host_protocol_v1.txt'
            need(sha((root/source).read_bytes())==digest,'source mismatch '+file)
    n=d['shots_saved']
    need(number(n) and n==len(rows) and sha(encode(rows))==d['times_sha256'] and sha(raw)==d['receipts_sha256'],'data binding')
    tag=d['contract']['tag'];image=d['contract']['image']
    need(d['contract']==image_contract(tag,image),'contract image')
    if (root/'stream_plan.json').is_file():
        pinned=read(root/'stream_plan.json')
        need(pinned['arms'][tag]['image']==image,'image absent from plan')
        if d['mode']=='duration':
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
        return result
    need(number(d['capacity']) and 1<=d['capacity']<=32,'active blocks')
    need(len(d['before'])==len(d['after'])==5,'guards')
    inputs(d,d['before']+d['after'])
    region=stream_meter.stream(d,rows)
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
