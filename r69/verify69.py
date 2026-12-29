"""Verify the complete crossover and the diagnostic location summaries."""
from pathlib import Path
import gzip,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review69 as v
from shapes69 import HOME,SIZE,LABELS,need,digest,encoded
def check():
    names=set()
    for row in (HOME/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=row.split('  ')
        need(f==Path(f).name and f not in names and digest((HOME/f).read_bytes())==h,'contents')
        names.add(f)
    need(names=={q.name for q in HOME.iterdir() if q.is_file()}-{'SHA256SUMS'},'files')
    b=(HOME/'capture69.json.gz').read_bytes()
    raw=gzip.decompress(b);data=json.loads(raw)
    need(encoded(data)==raw and digest(b)=='c5070579003dc598500797bfd663a834684c9e6c88465cea21f189850cdddd13','capture')
    result=v.review(data);result['capture']=digest(b)
    need(encoded(result)==(HOME/'analysis69.json').read_bytes().strip(),'aggregate')
    need(result['timing_eligible'] and result['nominated']==[] and result['duration_verdict'] is None,'screen')
    rows=data['rows'][24:]
    counts=[0,0,0,0]
    for q in rows:
        m=q['markers'];w=q['warps']
        if not m:continue
        need(m['changed']==0 and sum(x[1] for x in m['entry'])==170,'completeness')
        overloaded=m['entry'][-1][0]>48//w
        slow=q['wall_ns']>127000000
        counts[2*int(overloaded)+int(slow)]+=1
        if slow:need(all(x[0]>48//w for x in m['groups'] if x[4][2]==m['span_ns']),'last')
    need(counts==[141,0,0,3] and all(result['panels'][t]['total']['pre']==0 and
        result['panels'][t]['total']['post']==18 for t in LABELS),'strata')
    print('R69',result['launches'],result['words'],counts)
if __name__=='__main__':check()
