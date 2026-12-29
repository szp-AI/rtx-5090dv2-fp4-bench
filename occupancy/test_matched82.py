"""CPU checks with the public operand traces. Does not invoke a compiler."""
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched82 as audit


def check(value):
    if not value:
        raise AssertionError('unexpected comparison')


def test(root):
    result = audit.run(root,None)
    check(result['device_pass'] is None and result['local_rebuild'] is False)
    import choose82 as c
    data = c.s.read(root/'paths82.json.gz')
    body = data[0][1]
    k = next(i for i,x in enumerate(body) if len(x)==7)
    for j in range(7):
        changed = deepcopy(body)
        changed[k][j] ^= 4
        delta = audit.changes(body,changed)
        check((delta is not None)==(j==2))
    check(audit.changes(body,body[:-1]) is None)
    for block in result['optional_order']:
        for i,x in enumerate(block[0]):
            for y in block[0][i+1:]:
                check(sum(q.index(x)<q.index(y) for q in block)==3)
    # A stub returns a mismatched image with matching recorded instructions.
    def bad(folder,cases,orders):
        check(orders==[r['route'] for r in result['selected']])
        rows=[data[i] for i in audit.IDS]
        return [q for q,_ in rows], [b'bad']*5, [c.t.decode(q,v) for q,v in rows]
    with patch.object(c.s.b,'build',bad):
        try:
            audit.run(root,root)
        except ValueError as err:
            check(str(err)=='recompile differs')
        else:
            raise AssertionError('image substitution')
    print('Field isolation, truncation, mirrored orders and substituted-image controls passed')


if __name__=='__main__':
    test(Path(sys.argv[1]))
