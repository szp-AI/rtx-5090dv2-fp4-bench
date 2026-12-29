"""Verify the release seal plus complete counter and timing replay. Standard library only."""
from pathlib import Path
import sys,gzip,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import design as d,analyse,exposure
from design import digest,need,enc
def verify():
    items=(here/'SHA256SUMS').read_text('ascii').splitlines()
    seen=set()
    for line in items:
        sha,k=line.split('  ')
        need(Path(k).name==k and k not in seen,'manifest')
        d.pin(here/k,sha);seen.add(k)
    need(seen=={p.name for p in here.iterdir() if p.is_file()}-{'SHA256SUMS'},'files')
    path=here/'capture.json.gz';blob=path.read_bytes()
    raw=gzip.decompress(blob);q=json.loads(raw);need(enc(q)==raw,'canonical source')
    result=analyse.review_run(q)
    result['source_sha256']=digest(blob)
    need(enc(result)==(here/'analysis.json').read_bytes().strip(),'counter report')
    other=exposure.run(path)
    need(enc(other)==(here/'exposure.json').read_bytes().strip(),'sampling report')
    need(result['timing_usable'] and result['electrical']['consistent'] is True
        and result['continuous_verdict'] is None,'scope')
    need(other['quartet_inputs']==list(range(3,9)) and other['primary']==109 and
        other['software_flag']==92 and [other['plain'][n]['reads'] for n in d.TAGS]==[9,1,1,7],'sample counts')
    print('R65',len(q['rows']),result['all_words'],result['range_count'],other['primary'])
if __name__=='__main__':verify()
