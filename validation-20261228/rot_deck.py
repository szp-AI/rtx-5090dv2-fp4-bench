"""Fresh holdout inputs. No CUDA driver or GPU is used."""
from pathlib import Path
import sys,re
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'six_deck.py').is_file()else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
import rot_order as order,fp4_choices as tools,fp_route,mosaic_setup
from stream_protocol import need,sha,read,encode,WORDS
DECK=HERE/'rot_inputs.json'
def older(release):
    baseline=[*read(PUB/'fp4_inputs.json').values(),*read(PUB/'twelve_inputs.json').values(),
              read(PUB/'six_deck.json'),read(PUB/'mosaic_inputs.json'),
              read(release/'r61/host.json')['inputs']]
    seeds={v for r in baseline for v in r['seeds']}
    for s in ('oracle','ref510'):seeds.update(read(release/f'r60/{s}.json')['seeds'])
    outputs={r['output_sha256']for group in baseline for r in group['samples']}
    return seeds,outputs
def inspect(doc):
    need(doc.keys()=={'schema','families','gpu_runs'} and doc['schema']=='rotation-input-1' and
         doc['gpu_runs']==0 and set(doc['families'])==set(order.MODE),'shape')
    seeds=set();digest=set()
    previous=[read(PUB/q)for q in ('six_deck.json','mosaic_inputs.json')]
    layout=previous[0]['samples'][0]['input_sha256'][1]
    need(previous[1]['samples'][0]['input_sha256'][1]==layout,'layout reference')
    for old in previous:
        seeds.update(old['seeds'])
        for row in old['samples']:digest.update([*row['input_sha256'],row['output_sha256']])
    for mode in order.MODE:
        d=doc['families'][mode]
        need(d.keys()=={'device_run','ownership','samples','seeds'} and d['device_run']is False and
             len(d['seeds'])==len(d['samples'])==8,'new inputs')
        for j,(key,r)in enumerate(zip(d['seeds'],d['samples'],strict=True)):
            need(type(key)is str and str(int(key))==key and 2**63<=int(key)<2**64 and key not in seeds,'duplicate seed')
            seeds.add(key)
            need(len(r['input_sha256'])==2 and r['words']==WORDS and r['errors']==0 and
                 r['rounds']==(1 if j==0 else 32768),'shape')
            for col,k in enumerate([*r['input_sha256'],r['output_sha256']]):
                # The second operand of the non-scored one-round layout is fixed.
                if not j and col==1:
                    need(k==layout,'known short check')
                    continue
                need(re.fullmatch('[a-f0-9]{64}',k) and k not in digest,'digest collision')
                digest.add(k)
    return sha(encode(doc))
def build(release,ref,mode,frozen):
    need(mode in order.MODE,'program')
    tools.setup(release)
    import verify510
    known,outs=older(release)
    if frozen:
        inspect(frozen)
        keys=frozen['families'][mode]['seeds']
    else:keys=verify510.plan(7)
    need(not set(keys)&known,'untouched seeds')
    d,frames=verify510.prepare(ref,keys)
    if frozen:need(encode(d)==encode(frozen['families'][mode]),'reference mismatch')
    for sample,((a,b),c,n)in zip(d['samples'],frames,strict=True):
        need(not any(v.flags.writeable for v in (a,b,c)) and
           [sha(a),sha(b)]==sample['input_sha256'] and sha(c)==sample['output_sha256'] not in outs and
           c.nbytes==4*WORDS and n==sample['rounds'],'reference check')
    if mode=='mosaic':frames.extend(mosaic_setup.scaled())
    need(len(frames)==(8 if mode=='six' else 28),'separate scale cases')
    return d,frames
def host(mode,release,tool,ref):
    from bound_screen import fixed
    app,plan=fixed(mode)
    _,frames=build(release,ref,mode,read(DECK))
    images=app.deck.compile_all(release,tool)
    need(fixed(mode)==(app,plan) and all(sha(images[k])==r['image']for k,r in plan['arms'].items()),'original images')
    return frames,images,plan['arms']
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==4 and sys.argv[1]in ('--freeze','--host'),'offline')
    sys.addaudithook(fp_route.stop_external)
    release,ref=(Path(x).resolve(strict=True)for x in sys.argv[2:])
    if sys.argv[1]=='--freeze':
        need(not DECK.exists(),'already fixed')
        prior=None
    else:prior=read(DECK)
    test=dict(schema='rotation-input-1',gpu_runs=0,families={})
    for mode in order.MODE:
        test['families'][mode],frames=build(release,ref,mode,prior)
        print(mode,len(frames),'CPU reference frames',len(frames)*WORDS,flush=True)
        del frames
    print(inspect(test))
    if not prior:
        with DECK.open('xb')as f:f.write(encode(test))
    need(DECK.read_bytes()==encode(test),'unchanged inputs')
