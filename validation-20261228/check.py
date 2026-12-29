"""Offline reconstruction of public aggregates, compile choices and target arithmetic."""
from pathlib import Path
import hashlib,json,sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import snapshot,k780_compile as k,prl_dist
from snapshot import need
def verify():
    q=json.loads((base/'snapshot.json').read_bytes())
    snapshot.verify(q)
    d=json.loads((base/'k780_build.json').read_bytes())
    arms=d['arms'];variants=k.spec()
    need(set(arms)=={name+suffix for name in variants for suffix in ('','_check')},'images')
    found={};unique=[]
    for name,v in variants.items():
        for suffix in ('','_check'):
            label=name+suffix;m=arms[label]
            need((tuple(m['args']) if m['args'] else None)==v,'knob')
            need(m['registers']==255 and m['smem']==96272 and m['sites']['IMMA']==480,'code geometry')
            origin=found.setdefault(m['text_sha256'],label)
            need(m['same_code_as']==origin,'duplicate')
            if not suffix and label==origin and not (m['stores'] or m['loads'] or m['stack']):unique.append(name)
    need(len(unique)==9 and unique==d['eligible'] and 'fold28' in unique and arms['u6']['same_code_as']=='old','eligible')
    need(arms['old']['text_sha256']=='3550cc679c4593494ca364e3ca521a699ed75d4f25b1344a0dbfb649432b5763','R39')
    unit=2097152*2**32
    req=400*10**12*86400
    shares=(req+unit-1)//unit
    L=510*128*64*32768*2*128*2
    launches=(3352*10**12*1800+L-1)//L
    need((shares-1)*unit<req<=shares*unit and shares==3837,'share arithmetic')
    need(L==70093866270720 and launches==86079,'work arithmetic')
    return dict(measurements={k:q[k]['limit400'] for k in ('dv2','std')},
        eligible=unique,minimum_local_receipts=shares,sparse_logical_ops_per_launch=L,
        launches_at_exactly_1800s=launches)
def evidence():
    import prl_day,field_evidence,prl_headroom,stage_balance,contiguous
    from stream_protocol import read,WORDS
    load=lambda name:read(base/(name+'.json'))
    days=load('production_days')
    fixed=prl_day.verify(days)['fixed']
    main=field_evidence.validate(load('field_summary'))
    ops=prl_headroom.verify(load('prl_headroom'),days)
    import window_counts
    rolling=window_counts.verify(load('window_counts'),days)
    import prl_span
    spans=prl_span.check(load('prl_span'),days,load('window_counts'))
    q=ops['fixed']
    need(q['confirmed']==fixed['confirmed'] and
         q['target_shares']-q['confirmed']==main['shortfall'] and
         q['confirmed_th']==main['confirmed_th'],'fixed day relation')
    trials=main['short_trials']
    old=load('stage_basic')
    short=stage_balance.check(old)
    need(set(short)==set(trials['comparisons']) and
         all(t['tag']==trials['comparisons'][k]['arm'] and
             t['all']['base']['batches']==t['all']['candidate']['batches']==64 for k,t in short.items()),'short strata')
    out=dict(confirmed=q['confirmed'],local_th=q['confirmed_th'],
         local_400=fixed['passed_day'],settlement=None,power_complete=False,
         longest_fixed_400_s=spans['fixed']['confirmed']['seconds'],longest_history_400_s=spans['history']['confirmed']['seconds'],
         confirmed_windows=rolling['confirmed']['windows'],best_confirmed_th=rolling['confirmed']['maximum_th'],
         best_all_replies_th=rolling['all_replies']['maximum_th'],
         days_with_credits_at_400=sum(v['reaches_plus_job'] for v in ops['days']),
         fp4_candidate=trials['tag'],fp4_screen_launches=trials['launches'])
    if (base/'stage_all.json').exists():
        all_stages=stage_balance.check(load('stage_all'))
        need(all(short[k]==all_stages[k] for k in short) and len(all_stages)==6,'cross-trial')
        out['mirrored_comparisons']=3
    if (base/'pilot_comparison.json').exists():
        import pilot_compare
        v=pilot_compare.verify(load('pilot_comparison'))
        need(v['qualification'] is None and v['distinct_inputs']==256,'pilot scope')
        out['same_input_pilots']=len(v['cases'])
    for kind,file in [('matrix','matrix_pair'),('order','order_pair'),('twelve','twelve_pair')]:
        path=base/(file+'.json.gz')
        if path.is_file():
            import paired_release as pr
            article=read(path)
            need(article['kind']==kind,'trial label')
            t=pr.recompute(article)
            need(t['production_th'] is None and t['device_pass'] is None,'short results')
            out[kind+'_launches']=t['launches']
    if (base/'cycle_budget.json').exists():
        import cycle_budget
        c=cycle_budget.verify(load('cycle_budget'))
        import position_transfer
        split=position_transfer.verify(load('position_transfer'))
        out['slower_again_plain']=split['event']['same_plain']['up']
        out['counter_launches']=c['event']['n']
        out['model_only_mixed_maxima']=c['event']['marginal_full']
    if (base/'gpu_run.json').exists():
        import duration_profile,work_envelope,energy_sweep,watt_cross
        run=load('gpu_run');r=contiguous.check(run)
        if (base/'gap_comparison.json').exists():
            import gap_windows
            auxiliary=gap_windows.display(load('gap_comparison'))
            out['deferred_TOPS']=auxiliary['late']['whole_tops']
            out['deferred_windows']=auxiliary['result']['primary']
            if (base/'sustained_bands.json').exists():
                import sustained_bands
                levels=sustained_bands.verify(load('sustained_bands'))
                out['at_least_one_minute_gain_pct']=next(x['min_gain_pct'] for x in levels if x['seconds']==60)
        need(r['mode']=='duration' and run['tag']==trials['tag'] and r['words']==r['shots']*WORDS,'stream choice')
        if (base/'panel_sample.json').exists():
            import panel_replay
            sample=panel_replay.verify(load('panel_sample'),run)
            out['sample_available_for_replay']=sample['audited_if_replayed']
        periods=load('duration_profile');summary=duration_profile.summary(periods,run)
        env=work_envelope.verify(load('work_envelope'),run)
        scope=load('energy_sweep');e=energy_sweep.verify(scope,run)
        need([scope['endpoints'][k] for k in ('lower_mJ','upper_mJ')]==periods['energy_mJ'] and
             summary['achieved']==r['gate'],'periods')
        watts=watt_cross.verify(load('watt_cross'),run,periods)
        import flag_windows
        arms=flag_windows.check(load('flag_windows'),run,scope)
        out['fully_clear_30s_windows']=arms[-1]['windows']['clear']
        need(all(e['windows'][-1]['mean_W'][0]<=x<=e['windows'][-1]['mean_W'][1]
                 for x in watts['counter_W']),'energy coverage')
        out.update(tops=r['whole_tops'],seconds=r['seconds'],passed_3352=r['gate'],
            optimistic_1s_tops=env[0]['upper_tops'][0],
            energy_60s=next(v['progress'] for v in e['windows'] if v['seconds']==60),
            all_choices_5pct_1800=watts['ranges'][-1]['all_choices_ok']==1,
            counter_mismatch=e['flag_without_counter_progress'])
    else:
        need(not any((base/(k+'.json')).exists() for k in
                ('work_envelope','energy_sweep','duration_profile','watt_cross','panel_sample')),'unbound stream data')
    if (base/'warp_cycles.json').exists():
        import warp_cycles
        out['marker_sets']=len(warp_cycles.verify(load('warp_cycles')))
        if (base/'block_edges.json').exists():
            import block_edges
            intervals=block_edges.verify(load('block_edges'))
            out['blocks']=sum(v['blocks'] for v in intervals.values())
    if (base/'transfer_summary.json').exists():
        import transfer_plan
        tx=transfer_plan.summarize(load('transfer_summary'))
        need(tx['device_pass'] is None,'transport')
        out['transport_tests']=tx['shots']
    if (base/'extra_summary.json').exists():
        import extra_plan
        m=extra_plan.verify(load('extra_summary'))
        need(m['pool_th'] is None,'matrix')
        out['extra_layout_tests']=m['launches']
    if (base/'job_coverage.json').exists():
        import job_coverage
        out['job_duration_needed_ms']=job_coverage.verify(load('job_coverage'))['minimum_ms']
        if (base/'submission_windows.json').exists():
            import submission_windows as sw
            z=sw.verify(load('submission_windows'))
            out['submission_assumption_ms']=z['fixed']['1']['required_ms']
    if (base/'board_windows.json').exists():
        import board_windows
        records=board_windows.describe(load('board_windows'))
        out['board_trials']=len(records)
        out['over_by_energy_lower']=[q['test'] for q in records if q['settled']['over']]
    if (base/'session_extension.json').exists():
        import session_extension as ext
        out['rolling_through_last_report']=ext.verify(load('session_extension'))['confirmed']['total']
    if (base/'schedule_effect.json').exists():
        import schedule_effect as se
        out['best_observed_selection_estimate']=se.verify(load('schedule_effect'))['bundles']['all']['best_input']
    return out
def manifest():
    f=base/'SHA256SUMS'
    entries={}
    for line in f.read_text('ascii').splitlines():
        dig,name=line.split('  ',1);p=(base/name).resolve()
        need(base in p.parents and not (base/name).is_symlink() and name not in entries,'path')
        need(hashlib.sha256(p.read_bytes()).hexdigest()==dig,'changed '+name)
        entries[name]=dig
    need(all(n in entries for n in ['k780_compile.py','check.py','market.py','snapshot.py','snapshot.json','k780_build.json','README.md']),'manifest')
    return len(entries)
if __name__=='__main__':
    print('Verified files',manifest())
    history=prl_dist.validate(json.loads((base/'prl_history.json').read_bytes()))
    need({k:(v['windows'],v['maximum'],v['goal_hits']) for k,v in history.items()}==
       {'pooled':(477466,2760,0),'2.22.7':(175437,2760,0),'2.23.0':(215528,2717,0)},'history')
    import fp4_registry as registry,matched,stream_protocol as protocol
    plan=protocol.read(base/'stream_plan.json')
    need(len(plan['arms'])==52 and len(registry.pool())==44,'FP4 cases')
    need(plan['screen']['tags']==registry.pool() and plan['paired']['design']==matched.layout(),'trial plan')
    need(plan['main_manifests']==['f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344',
          '0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39'],'expected identities')
    for row in plan['input_controls']:
        raw=json.dumps(row['plan'],sort_keys=True,ensure_ascii=True,indent=2).encode('ascii')
        need(protocol.sha(raw)==row['lock']['plan'],'plan checksum')
    fixtures=protocol.read(base/'fp4_inputs.json')
    need(len({r['output_sha256'] for q in fixtures.values() for r in q['samples']})==36,'separate input sets')
    import contiguous,prl_power_pair as power
    cpu=contiguous.check(protocol.read(base/'cpu_transport.json'))
    need(cpu['shots']==86080 and cpu['words']==359635353600 and cpu['whole_tops'] is None and
         cpu['gate'] is None and cpu['mode']=='host','host-only')
    pairs,_=power.validate(protocol.read(base/'power_history.json'))
    need([pairs[-1][s]['receipts'] for s in ('high','low')]==[2303,2207],'receipt counts')
    probes=protocol.read(base/'warp_compile.json')
    need(len(probes)==8,'probe count')
    for key in ('q0','p2x4w8u32r','p4x2w8u32r','c4x64'):
        need(probes[key]['image']==plan['arms'][key]['image'],'marker control')
        for v in (probes[key],probes[key+'_m']):
            need(v['stores']==v['loads']==v['stack']==0 and v['warps']*v['nt']>0 and
                 sum(z['mma'] for z in v['loops'])==sum(z['mma'] for z in probes[key]['loops']),'marker machine code')
    import receipt_energy as energy
    first=energy.verify(protocol.read(base/'receipt_first.json'))['discovery']
    s=first['meters'][0];u=s['raw']['low_util']
    need([first['receipts'],first['close_spans'],first['time_to_job'],s['eligible'],u['total_low'],u['near_low'],u['shift_max']]
         ==[1308,4,27,255,207,179,22] and abs(s['equivalent_J']-6.90722542346)<1e-8,'first half')
    print(json.dumps(verify(),indent=2))
    print(json.dumps(evidence(),indent=2,allow_nan=False))
