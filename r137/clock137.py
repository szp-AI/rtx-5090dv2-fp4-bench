"""Additional offline checks for real public measurements and complete R134 screens."""
from pathlib import Path
from struct import pack
import sys,json,gzip,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ms137
from base137 import HERE,ROOT,sha,need,enc,verified
LOCKS={"64":"72ef3dd81c6180e9549dca62c6369bfb0e586dfc76b16a21dd08ab5a9a5a7f98",
       "65":"d6b08612aa6c132d644aeee5bf79e39423edcdbbf25276089f817708991f3fb9",
       "67":"5fb222a63402d087b445e56a6d3253933eebd881bb6b2728337d698284a2c88f",
       "69":"dc5b7973f6c141e27f0567d59217e5ee8b0423110780ea09af3f41d3838b2cba",
       "70":"4d45cef2dec51cd5bf811e6fd7935cdfb5ac25a8dd1bb816e2fc778bce299028",
       "71":"c2a353002cd65bdf17ee9bb1fd36e8d650a11b6d969d6898de70e2fc5279ad57",
       "72":"8e6fa393bc614938a1f9a1032474024aab9b847acc30c7b372c6eea4fef5c5fa",
       "73":"bd6e6943cbd4bb585f2ddef985bc083d509a264048595268bd7aca7b29667e74",
       "74":"9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2",
       "78":"f40becde581e3f5d80779e3d09d2435d6547373fe1988cff271bb8ad3faa5498"}
def captures(n,lock):
    folder=ROOT/('r'+n)
    manifest=(folder/'SHA256SUMS').read_bytes()
    need(sha(manifest)==lock,'historical contents')
    def read(f,h):
        need(Path(f).name==f and not (folder/f).is_symlink(),'capture path')
        b=(folder/f).read_bytes()
        need(sha(b)==h,'capture file')
        return json.loads(gzip.decompress(b))
    hashes={s[66:]:s[:64] for s in manifest.decode('ascii').splitlines() if s.endswith('.json.gz')}
    need(hashes,'historical list')
    if n=='74':
        for tag in ('pilot','duration'):
            buf=bytearray()
            for j,f in enumerate(sorted(x for x in hashes if x.startswith(tag))):
                q=read(f,hashes[f])
                need(f==tag+('%02d'%j)+'.json.gz' and q['sequence']==j and q['offset']==len(buf) and
                     q['mode']==tag,'part index')
                buf.extend(base64.b64decode(q['bytes'],validate=True))
            d=json.loads(gzip.decompress(buf))
            need(d['mode']==tag and d['complete'] is True,'mode')
            yield tag,[r[8:14] for r in d['segment']['rows']]
    else:
        for f,h in sorted(hashes.items()):
            d=read(f,h)
            if n in ('70','73'):yield f,[r[8:14] for s in d['segments'] for r in s['rows']]
            else:yield f,[[r['event_ns']] for r in d['rows']]
def history():
    out=[]
    for n,h in LOCKS.items():
        for f,rows in captures(n,h):
            width=6 if n in ('70','73','74') else 1
            need(rows and all(len(v)==width for v in rows),'clock columns')
            values=[v for row in rows for v in row]
            size=ms137.verify(values)
            need(all(ms137.from_float(z)==z for z in values),'forward control')
            out.append(dict(source=int(n),file=f,rows=len(rows),count=size,minimum_ns=min(values),
                maximum_ns=max(values),u32le=sha(pack('<%dI'%size,*values))))
    need(len(out)==16 and sum(v['count'] for v in out)==409374,'historical population')
    return dict(pins=LOCKS,series=out)
def audit(data):
    counts=ms137.screen(data)
    z,old=verified.ev.read(data)
    need(counts==[[r['stage'],r['checked']] for r in z['clock_checks']],'coverage')
    return dict(all_checked=counts,selected_stage=z['selected_stage'],continuous_result=None)
def main():
    args=sys.argv[1:]
    file=HERE/'history137.json'
    if args in (['--save'],['--history']):
        v=enc(history())+b'\n'
        if args==['--save']:
            with file.open('xb') as out:out.write(v)
        need(v==file.read_bytes(),'history')
        print('16 historical captures, 409374 convertible events',sha(v))
    else:
        need(len(args)==2 and args[0]=='--screen','usage')
        print(enc(audit(verified.read_file(Path(args[1])))).decode())
if __name__=='__main__':main()
