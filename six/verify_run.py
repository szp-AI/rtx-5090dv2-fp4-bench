"""Offline only. Reopen the screen, pilot and two manifests before any duration verdict."""
from pathlib import Path
import argparse
import json
import sys
import subprocess
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
import continuous as run
from stream_protocol import NS,DURATION,read,need,sha,encode,threshold


def dual(folder,locks):
    py=run.review.review(folder,locks)
    js="""const {inspect}=require('./stream_exact.cjs');
    process.stdout.write(JSON.stringify(inspect(process.argv[1],process.argv.slice(2))));"""
    node=json.loads(subprocess.check_output(['node','-e',js,str(folder),*map(str,locks)],
                                             cwd=run.V,timeout=240))
    d=read(folder/'run.json.gz')
    r=py['rate']
    need(d['format']=='dv2-six-1' and py['artifact']==sha(encode(d)) and
         py['tag']==run.TAG and py['validated'] is True,'artifact binding')
    need((r['mode'],r['shots'],r['words'],r['monotonic_ns'],r['batches'])==
         (node['mode'],node['verified_shots'],node['words'],node['elapsed_ns'],node['groups'])
         and node['inputs']==2*run.EPOCH,'independent totals')
    if d['mode']=='host':
        need(node['device_rate'] is node['threshold'] is py['device_pass'] is None,'CPU scope')
    else:
        need(node['threshold'] is r['rate_threshold'] and
             abs(node['device_rate']-r['full_rate'])<1e-8,'independent rates')
    return py,d


def verdict(py,d,pilot,proof):
    need(d['mode']=='duration' and py['needs_screen_and_pilot'] is True and
         py['device_pass'] is None and pilot['mode']=='pilot','duration scope')
    need(d['pilot_artifact']==sha(encode(pilot))==proof['pilot_artifact'] and
         d['screen_file']==pilot['screen_file']==proof['screen_file'] and
         d['contract']==pilot['contract']==proof['contract'],'unlinked stages')
    rate=py['rate']
    need(rate['monotonic_ns']>=DURATION and rate['mode']=='duration','complete exposure')
    need(py['telemetry']['max_gap_ns']<=NS,'monitor gap')
    return threshold(rate['shots'],rate['monotonic_ns'])


def verify(folder,locks,release=None,screen=None,pilot=None):
    py,d=dual(folder,locks)
    result=dict(mode=d['mode'],shots=py['rate']['shots'],words=py['rate']['words'],
                elapsed_ns=py['rate']['monotonic_ns'],dual_replay=True,device_pass=None)
    if d['mode']=='host':
        return result
    need(screen and release,'provide screen and locked release')
    args=SimpleNamespace(screen=screen,release=release,mode=d['mode'],pilot=pilot,locks=locks)
    proof=dict(contract=d['contract'])
    if d['mode']=='duration':
        need(pilot,'missing pilot')
        _,p=dual(pilot,locks)
    run.admission(args,proof)
    need(d['screen_file']==proof['screen_file'],'different screen')
    if d['mode']=='duration':
        result['device_pass']=verdict(py,d,p,proof)
    result.update(tops=py['rate']['full_rate'],coverage=py['telemetry']['n'])
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('locks',type=Path,nargs=2)
    for k in ('release','screen','pilot'):
        cli.add_argument('--'+k,type=Path)
    a=cli.parse_args()
    print(json.dumps(verify(a.folder.resolve(),[q.resolve() for q in a.locks],
                            a.release,a.screen,a.pilot),indent=2))


if __name__=='__main__':
    main()
