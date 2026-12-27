"""CPU file tests only. No trusted runtime libraries or measurement required."""
import sys, argparse, tempfile, json, runpy
from pathlib import Path
def verify(ok, message):
    if not ok:raise ValueError(message)
def refuses(fn,*args):
    try:fn(*args)
    except (ValueError,FileExistsError):return
    raise AssertionError('invalid input accepted')
def main():
    here=Path(__file__).resolve().parent
    m=runpy.run_path(str(here/'prepare_host.py'))
    p=argparse.ArgumentParser()
    p.add_argument('--helper',type=Path,default=here.parent.parent/m['helper'])
    a=p.parse_args()
    src=a.helper.read_bytes()
    f=m['prepare_bytes']
    cr=f(src)
    lf=cr.replace(b'\r\n',b'\n')
    verify(f(cr)==f(lf)==cr and m['sha'](lf)==m['lf'] and m['sha'](cr)==m['crlf'],'fixture')
    verify(lf.endswith(b'\n') and lf.count(b'\n')==446,'size')
    bad=[b'',b'\xef\xbb\xbf'+lf,lf[:-1],cr[:-2],cr+b'\r\n',lf+b'\n',b'\0'+lf[1:],
         lf.replace(b'\n',b'\r'),lf[:500]+bytes([lf[500]^1])+lf[501:]]
    for b in bad:refuses(f,b)
    mixed=0
    for k,x in enumerate(lf):
        if x==10:
            refuses(f,lf[:k]+b'\r'+lf[k:])
            mixed+=1
    for k,x in enumerate(cr):
        if x==13:
            refuses(f,cr[:k]+cr[k+1:])
            mixed+=1
    verify(mixed==892,'mixed coverage')
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        h=tmp/'in.py'
        q=tmp/'new'
        srcs=m['files'](a.helper)
        for b in (lf,cr):
            h.write_bytes(b)
            verify(m['files'](h)==srcs and h.read_bytes()==b,'source preservation')
        h.write_bytes(bad[-1])
        refuses(m['files'],h)
        refuses(m['files'],tmp/'absent')
        refuses(m['stage'],h,srcs)
        verify(h.read_bytes()==bad[-1],'existing file')
        m['stage'](q,srcs)
        def scan():return {x.relative_to(q).as_posix():x.read_bytes() for x in q.rglob('*') if x.is_file()}
        verify(len(srcs)==38 and scan()==srcs,'stage')
        sentinel=q/m['helper']
        sentinel.write_bytes(b'do not overwrite')
        before=scan()
        refuses(m['stage'],q,srcs)
        verify(scan()==before,'existing directory')
        refuses(m['exact'],sentinel,m['crlf'])
    verify(a.helper.read_bytes()==src,'original')
    print(json.dumps(dict(files=len(srcs),changed_inputs=len(bad)+mixed,mixed=mixed,
                          original_intact=True,device_run=False),sort_keys=True))
if __name__=='__main__':main()
