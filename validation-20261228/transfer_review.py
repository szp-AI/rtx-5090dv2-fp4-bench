"""Offline replay of the buffer crossover, including every per-shot receipt."""
from pathlib import Path
import sys,json,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import NS,N,EPOCH,need,number,read,sha,encode,save,image_contract,locks,summary,receipts_ok
import transfer_plan as plan,stream_review as audit,stream_meter as meter,client_watch,pdh_spacing
from transfer_plan import SIZE,ORDER,RUNS,TAG
START=18
WIDTH=SIZE+2
END=START+RUNS*WIDTH
RECORD_BYTES=(96+128//N)*SIZE
def check_episode(d,checks,meta,i):
    base=START+i*WIDTH
    stop=base+WIDTH-1
    origin=meta['origin_ns'];elapsed=meta['elapsed_ns'];before=meta['before_join_ns'];after=meta['after_join_ns']
    rows=meta['rows'];gaps=meta['gaps']
    need((meta['epoch'],meta['rotation'])==ORDER[i] and meta['route']==plan.route(ORDER[i][1])
         and meta['mode']=='pilot' and len(rows)==len(gaps)==SIZE,'episode identity')
    stat=summary(rows,'pilot',elapsed)
    need(encode(stat)==encode(meta['score']) and all(number(k) for k in (origin,before,after))
         and rows[-1][6]<=before<=after<=elapsed and checks[base][1]<=origin
         and origin+after<=checks[stop][0]<=checks[stop][1]<=origin+elapsed<=checks[stop+1][0],'boundaries')
    for j,(row,gap) in enumerate(zip(rows,gaps)):
        x,y=checks[base+j+1]
        prev=rows[j-1][3] if j else 0
        need(origin+prev<=x<=y<=origin+row[0],'guard alignment')
        need(number(gap) and ((gap==0) if j==0 else
            gap+row[8]+rows[j-1][8]<=row[4]-rows[j-1][1]+2_000_000),'kernel gap')
    audit.fifo(rows,dict(origin_ns=origin,checkpoints=d['checkpoints'][base-START:stop+1],samples=d['samples']))
    audit.ordered_streams(rows)
    return dict(segments=plan.compress(rows,gaps),elapsed_ns=elapsed,
                compute_span_ns=meta['compute_span_ns'],last_join_ns=elapsed-rows[-1][6])
def derive(d,raw,folders):
    spec=plan.contract()
    need(d['complete'] is d['verified_constants'] is True and 'exception_type' not in d and
         d['format']=='buffer-crossover-1' and d['binding']==plan.sealed() and
         d['contract']==image_contract(TAG,spec['image']) and len(d['runs'])==RUNS,'run incomplete or identity')
    need(d['receipts_sha256']==sha(raw) and len(raw)==RUNS*RECORD_BYTES,'raw receipts')
    epochs,leaves,roots=locks(folders,d['contract'],'pilot')
    need(epochs==d['epochs'] and [q['lock']['manifest'] for q in epochs]==spec['manifests'],'manifest')
    forced=set(range(13))|{END+5,END+6}
    for base in range(START,END,WIDTH):forced.update([base,base+WIDTH-1])
    need(len(d['checkpoints'])==END+7 and len(d['before'])==len(d['after'])==5,'checkpoint count')
    checks=meter.replay(d,forced)
    client_watch.audit(d)
    pdh_spacing.audit(d)
    audit.inputs(d,d['before']+d['after'])
    audit.controls_fit(d,END-20,read(root/'stream_plan.json')['arms'][TAG]['nt'])
    region=meter.region(d,d['checkpoints'][START][1],d['checkpoints'][END-1][1])
    records=[]
    for i,meta in enumerate(d['runs']):
        epoch=ORDER[i][0];start=epoch*EPOCH
        part=raw[i*RECORD_BYTES:(i+1)*RECORD_BYTES]
        need(sha(part)==meta['receipts'],'round binding')
        receipts_ok(part,[epochs[epoch]],leaves[start:start+SIZE],roots[start//N:(start+SIZE)//N],SIZE)
        records.append(check_episode(d,checks,meta,i))
    doc=dict(contract=d['binding'],duration_claim=None,uninterrupted_telemetry=region['max_gap_ns']<=NS,
             max_gap_ns=region['max_gap_ns'],sensor_queries=region['n'],records=records)
    plan.summarize(doc)
    return doc
def review(folder,folders):
    return derive(read(folder/'run.json.gz'),(folder/'receipts.bin').read_bytes(),folders)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path);p.add_argument('locks',nargs=2,type=Path)
    a=p.parse_args()
    doc=review(a.folder,a.locks)
    path=root/'transfer_summary.json'
    if not path.exists():save(path,doc,False)
    need(encode(read(path))==encode(doc),'changed observation')
    print(json.dumps(plan.summarize(doc),allow_nan=False,indent=2))

