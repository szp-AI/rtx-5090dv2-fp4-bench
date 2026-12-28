"""An opt-in stream for the linear six-fragment kernel. Defaults to CPU-only preflight."""
import argparse
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns as clock
import shutil
import sys
HERE=Path(__file__).resolve().parent
V=HERE.parent/'validation-20261228'
sys.path[:0]=[str(HERE),str(V)]
import trial
import oracle
import six
import stream_device as sd
import stream_run as run
import stream_review as review
from stream_protocol import (N,EPOCH,OPS,FLIGHT,RING,WORDS,LANES,MODE,RULE,COLUMNS,
                             DURATION,GOAL,encode,sha,read,save,need,locks,image_contract)
TAG='linear'
SOURCES=('six/six.py','six/oracle.py','six/trial.py','six/continuous.py',
         'six/matrix.json','six/reference.json',
         'validation-20261228/stream_protocol.py','validation-20261228/stream_device.py',
         'validation-20261228/stream_run.py','validation-20261228/stream_plan.json',
         'validation-20261228/fp4_registry.py','validation-20261228/fp4_choices.py')


def spec(release):
    frozen=review.plan()
    arm=trial.pick(release)[TAG]
    need((arm['grid'],arm['nt'],arm['reg'],arm['eligible'])==(680,256,63,True),'linear kernel')
    ref=trial.locked('reference.json',trial.REF)
    controls=read(release/'r61/host.json')['inputs']
    controls['ownership']=[dict(blocks=680,copies_per_word=1,warps=8,words=WORDS,order='012345')]
    for q in ref['probes']:
        row=controls['samples'][q['index']]
        need(row['input_sha256'][0]==q['raw'] and q['rounds']==row['rounds'],'probe origin')
        row.update(input_sha256=[q['raw'],q['meta']],output_sha256=q['golden'])
    need(six.OPS==OPS and six.WORDS==WORDS and frozen['stream_rule']==RULE,'work convention')
    return dict(arms={TAG:arm},main_manifests=frozen['main_manifests'],controls=controls,
        sources={s:sha((HERE.parent/s).read_bytes()) for s in SOURCES},rule=RULE,ops=OPS,
        group=N,limit_ns=DURATION,goal=GOAL,device_observation=False)


def prepare(a):
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    mods=sd.imports(a.release/'r61',a.build)
    rule=review.plan(True)
    need(spec(a.release)==rule,'six plan mismatch')
    contract=image_contract(TAG,rule['arms'][TAG]['image'])
    frozen=review.plan()
    need(all(read(folder/'lock.json')==v['lock'] and read(folder/'plan.json')==v['plan']
             for folder,v in zip(a.locks,frozen['input_controls'],strict=True)),'lock order or revision')
    mode='duration' if a.mode=='preflight' else a.mode
    epochs,leaves,roots=locks(a.locks,contract,mode)
    need(len(epochs)==2 and len(leaves)==2*EPOCH,'two distinct epochs')
    engines=sd.engines(epochs,*mods[:2])
    count=len(leaves) if mode=='duration' else a.count
    need(mode=='duration' or N<=count<=4096 and count%N==0,'bounded rehearsal')
    meta=dict(format='dv2-six-1',mode=mode,complete=False,plan=review.SIX_PIN,contract=contract,
              epochs=epochs,sources=rule['sources'],columns=COLUMNS,lanes=LANES,rule=RULE,
              fixture=MODE,ring=RING,flight=FLIGHT,limit=count,attempted_gpu=False,negative_controls=26)
    return rule,mods,engines,run.Ledger(epochs,leaves,roots),meta


def hardware_inputs(a,rule):
    ref,mats=oracle.controls(a.release,a.reference)
    need(ref==trial.locked('reference.json',trial.REF),'controls')
    for ((x,y),gold,n),row in zip(mats,rule['controls']['samples'],strict=True):
        need(n==row['rounds'] and [sha(x.tobytes()),sha(y.tobytes())]==row['input_sha256']
             and sha(gold.tobytes())==row['output_sha256'],'control arrays')
    (actual,binary),=six.build(a.release,a.compiler,[(*trial.FIXED,TAG)])
    need(actual==rule['arms'][TAG] and sha(binary)==actual['image'],'machine code')
    return mats,binary


def admission(a,meta):
    raw=a.screen.read_bytes()
    screen=trial.review_doc(a.release,trial.pick(a.release),read(a.screen))
    need(screen['status']=='SCREEN_ONLY' and not screen['issues'],'incomplete short trial')
    meta['screen_file']=sha(raw)
    if a.mode=='duration':
        pilot=read(a.pilot/'run.json.gz')
        need(pilot['mode']=='pilot' and pilot['screen_file']==meta['screen_file'] and
             pilot['contract']==meta['contract'],'pilot lineage')
        checked=review.review(a.pilot,a.locks)
        need(checked['validated'] and checked['telemetry']['max_gap_ns']<=10**9,'pilot coverage')
        meta['pilot_artifact']=checked['artifact']


def device_trial(a,prepared,inputs):
    rule,mods,engines,ledger,meta=prepared
    mats,binary=inputs
    dev,observer=mods[2:4]
    meta.update(controls=rule['controls'],attempted_gpu=True)
    quiet,eng=observer.dependencies()
    sd.wait_idle(quiet,a.wait)
    with ExitStack() as monitoring:
        w=observer.Monitor(monitoring,meta,quiet,eng)
        try:
            w.ready()
            try:
                with ExitStack() as resources:
                    driver=sd.GPU(resources,w,dev,TAG,rule['arms'][TAG],binary,meta)
                    need(meta['capacity']==4,'driver occupancy changed')
                    w.guard(True)
                    meta['before']=driver.controls(mats,[0,1,2,3,4],w)
                    run.measure(driver,w,engines,meta,ledger,meta['limit'])
                    meta['after']=driver.controls(mats,[5,6,7,8,0],w)
                    w.guard(True)
                    meta['final_check']=True
                    need(meta['seen'],'missing own context')
            finally:
                w.guard(True)
                meta['after_release']=True
        finally:
            meta['end_ns']=clock()-w.t0


def execute(a):
    prepared=prepare(a)
    rule,mods,engines,ledger,meta=prepared
    if a.mode!='host':
        mats=hardware_inputs(a,rule)
        if a.mode=='preflight':
            print('CPU only: two epochs,',len(ledger.leaves),'distinct shots,',len(mats[0])*WORDS,
                  'control words, matching linear image, no device')
            return
        admission(a,meta)
    dest=a.target
    need(shutil.disk_usage(dest.parent).free>320*2**20,'storage buffer')
    dest.mkdir()
    try:
        if a.mode=='host':
            run.measure(sd.CPU(engines),None,engines,meta,ledger,meta['limit'])
        else:
            device_trial(a,prepared,mats)
        meta['complete']=True
    except BaseException as error:
        meta.update(complete=False,exception_type=type(error).__name__)
        raise
    finally:
        meta['shots_saved']=len(ledger.rows)
        meta['times_sha256']=save(dest/'times.json.gz',ledger.rows)
        raw=bytes(ledger.raw)
        with (dest/'receipts.bin').open('xb') as out:
            out.write(raw)
        need((dest/'receipts.bin').read_bytes()==raw,'receipt readback')
        meta['receipts_sha256']=sha(raw)
        save(dest/'run.json.gz',meta)
    checked=review.review(dest,a.locks)
    print('Replayed',a.mode,checked['rate']['shots'],'shots. Run independent replay before reporting.')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    def path(s):
        return Path(s).resolve()
    cli.add_argument('release',type=path)
    cli.add_argument('build',type=path)
    cli.add_argument('locks',nargs=2,type=path)
    cli.add_argument('--mode',choices=['preflight','host','pilot','duration'],default='preflight')
    for key in ('compiler','reference','screen','pilot','target'):
        cli.add_argument('--'+key,type=path)
    cli.add_argument('--count',type=int,default=64)
    cli.add_argument('--wait',type=int,default=30)
    a=cli.parse_args()
    need(0<=a.wait<=240 and (a.target is None)==(a.mode=='preflight'),'target or wait')
    need(a.mode=='host' or (a.reference and a.compiler),'reference and compiler')
    need(a.mode not in ('pilot','duration') or a.screen,'supervised screen required')
    need(a.mode!='duration' or a.pilot,'replay pilot before duration')
    execute(a)


if __name__=='__main__':
    main()
