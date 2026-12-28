"""Select the column-wise full-factorial subset before any device run."""
from pathlib import Path
import sys,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import chains,wide
from wide import need,digest,canonical
import plan12,protocol as p,review,balance,trial12
def invert(plane,r,c,tile):
    h,w=wide.shape(tile)
    y,x=r//16,c//8
    lane=(r%8)*4+(c%8)//2
    word=2*((r//8)%2)+c%2
    if plane<2:
        wi=4*plane+2*(y//4)+x//4
        fragment=4*(y%4)+x%4
    else:
        wi=(8//w)*(y//h)+x//w
        fragment=16+w*(y%h)+x%w
    return wi,lane,fragment,word
def ownership(tile):
    h,w=wide.shape(tile)
    seen=bytearray(24576)
    for i in range(8):
        for j in range(24):
            if j<16:
                panel=i//4
                y=4*((i//2)%2)+j//4
                x=4*(i%2)+j%4
            else:
                panel=2
                y=h*(i//(8//w))+(j-16)//w
                x=w*(i%(8//w))+(j-16)%w
            for lane in range(32):
                for q in range(4):
                    r=y*16+lane//4+8*(q//2);c=x*8+2*(lane%4)+q%2
                    a=8192*panel+r*64+c
                    need(0<=r<128 and 0<=c<64 and 0<=a<len(seen) and not seen[a],'destination')
                    need(invert(panel,r,c,tile)==(i,lane,j,q),'inverse')
                    seen[a]=1
    need(all(seen) and len(seen)*170==p.WORDS,'ownership')
    need(170*8*24*65536*32768==p.OPS,'work')
    return dict(parts=[[4,4],[h,w]],total_words=len(seen)*170,ops=p.OPS,warps=1360,chains=32640)
def images():
    data=chains.inventory()
    receipt=json.loads((here/'carry.json').read_bytes())
    arms={'q0':p.prepared()['q0']}
    selected=chains.chosen()
    for item in data:
        case=item['case']
        if case!=['q0'] and case not in selected:continue
        t='q0' if case==['q0'] else chains.name(case)
        g=receipt[t];loop=item['loops'][0]
        need(g['matrix']==loop['mma'] and g['loop_slots']==loop['count'] and g['pairs_per_sm']==192
            and g['reuse']==item['reuse'] and g['locations']==item['stores_out'],'chains')
        if t=='q0':
            need(item['cubin_sha256']==arms[t]['image'] and item['registers']==arms[t]['reg']
                and item['ptx_sha256']==arms[t]['ptx'] and g['chains']==16,'baseline')
        else:
            need(t not in arms and g['chains']==24 and g['locations']==96 and
                g['parts']==sorted([[4,4],list(wide.shape(case[1]))]) and
                0<item['registers']<=255 and case[0]==8 and case[2]=='cols','shape')
            arms[t]=dict(nt=256,grid=170,blocks=1,reg=item['registers'],case=case,
                image=item['cubin_sha256'],ptx=item['ptx_sha256'],source=item['unit_sha256'])
        need(sum(map(int,g['slots'].values()))==g['matrix'] and
            sum(int(k)*v for k,v in g['slots'].items())==g['loop_slots']*g['chains'],'spacing')
    need(len(arms)==len({z['image'] for z in arms.values()})==13 and set(arms)==set(receipt),'images')
    return arms
def specification(inputs):
    seeds=inputs['seeds']
    old=review.frozen()
    deny=old['inputs']['seeds']+balance.frozen(old)['inputs']['seeds']+trial12.frozen()['inputs']['seeds']
    for key in ('oracle.json','ref510.json'):deny+=json.loads((p.cpu/key).read_bytes())['seeds']
    need(len(seeds)==len(set(seeds))==11 and not set(seeds)&set(deny),'freshness')
    samples=inputs['samples']
    need(inputs['device_run'] is False and len(samples)==11 and len({x['output_sha256'] for x in samples})==11 and
         all(x['rounds']==(32768 if j else 1) and x['errors']==0 and x['words']==p.WORDS for j,x in enumerate(samples)),'outputs')
    arms=images()
    return dict(arms=arms,shape={k:ownership(k) for k in 'hv'},schedule=plan12.schedule(arms,seeds),
       inputs=inputs,files={k:digest((here/k).read_bytes()) for k in ('binaries.json','extended.json','carry.json')},
       device_run=False)
def make(reference,plan=None):
    import verify510
    seeds=plan['inputs']['seeds'] if plan else verify510.plan(10)
    inputs,buffers=verify510.prepare(reference,seeds)
    inputs.pop('ownership')
    doc=specification(inputs)
    if plan:need(plan==doc,'full references')
    return doc,buffers
def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'python -I -B plan24.py R36_REFERENCE')
    dest=here/'targets24.json'
    old=json.loads(dest.read_bytes()) if dest.exists() else None
    q,_=make(Path(sys.argv[1]).resolve(strict=True),old)
    if not dest.exists() and here.name=='wide':
        with dest.open('xb') as f:f.write(canonical(q))
    need(canonical(q)==dest.read_bytes(),'bound plan')
    print('Host only.',sum(row['words'] for row in q['inputs']['samples']),'words.',digest(canonical(q)))
if __name__=='__main__':main()
