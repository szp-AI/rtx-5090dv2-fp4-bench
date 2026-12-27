"""Byte-for-byte host rebuild of the recorded compiler sweep. No GPU calls."""
from pathlib import Path
import sys,json,gzip,hashlib
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import screen60,four60,extend,single
from screen60 import need,exact
digest=['671a9ed6e71510361b34b250fc357049853e284c297740b977b7c07c86d740ad',
        '04680aa2afa836d51871b972b51681d34705a111f8047af056a7668cdf140b27',
        '4b2880bd6a206d65e0bccfc8ef561722a12c7acf932675c13d3e7d792b0c6ced',
        'fbcbf8eda2204401c64f92e09f7cb67a2bf0150d93a9cebbb94a7f389b2bc334']
def groups():
    return [(screen60.prelim(),screen60.sweep),(four60.first(),four60.build_set),
            (extend.variants(),four60.build_set),(single.cases(),single.build)]
def recorded():
    archive=json.loads(gzip.decompress((base/'compiled.json.gz').read_bytes()))
    need(len(archive)==4,'sweeps')
    for (cases,_),rows,h,eol in zip(groups(),archive,digest,['\r\n']*3+['\n']):
        need([v['case'] for v in rows]==cases,'order')
        raw=''.join(json.dumps(r,separators=(',',':'))+eol for r in rows).encode()
        need(hashlib.sha256(raw).hexdigest()==h,'compiler transcript')
    return archive
def rebuild(folder):
    for i,((cases,fn),rows) in enumerate(zip(groups(),recorded())):
        observed=list(fn(folder,cases))
        need(rows==observed,'compiler mismatch '+str(i))
        print('Matched',len(rows),flush=True)
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2,'python -I -B rebuild.py NVRTC_DIR')
    rebuild(Path(sys.argv[1]).resolve(strict=True))
