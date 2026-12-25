"""Optional q16 CUPTI diagnostic bundle preparer. No CUDA device and no changes to GPU settings."""
from k780_build36 import binding,fixture,compile36,check,r,Path,digest,BASE,json,IM
from k780_audit36 import read,validate_short

def prepare_inputs(args):
    binding()
    check(not args.device,'preparation only')
    check(read(BASE/'r36'/'raw'/'end.json.gz').get('all_done') is True,'complete capture required')
    recorded=read(BASE/'r36'/'raw'/'q.json.gz')
    validate_short(recorded,False)
    seed=int(recorded['plan']['seeds'][12])
    out=BASE.parent/'q36-profile-inputs'
    out.mkdir(exist_ok=True)
    cub,meta=compile36(args)['q16']
    check(digest(cub)==IM['q16']['cubin_sha256'],'image')
    (out/'q16.cubin').write_bytes(cub)
    vectors=[]
    for j,s in enumerate([None,seed]):
        (xs,m),gold=fixture(s)
        want=recorded['plan']['bindings'][12] if j else recorded['plan']['layout']
        check(m['wire36']==want,'same input')
        for name,x in zip(['panel','descriptor'],xs):
            (out/(str(j)+name+'.bin')).write_bytes(x.tobytes())
        vectors.append(want)
    spec=dict(seed=str(seed),cubin=meta['cubin_sha256'],bindings=vectors)
    data=(json.dumps(spec,indent=2)+'\n').encode()
    (out/'spec.json').write_bytes(data)
    print('input manifest SHA-256',digest(data))

if __name__=='__main__':prepare_inputs(r.parse(__doc__))
