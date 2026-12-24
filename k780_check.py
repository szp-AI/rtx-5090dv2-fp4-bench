"""CPU model of shared-memory grouping. Python 3.10+ and NumPy. No mining or GPU."""
import json
import numpy as np

W = np.array([10, 10, 16, 16], dtype=np.int32)
BINS = np.arange(8)
LANES = np.arange(16)
STREAM = np.arange(4)
FULL = np.arange(128)
MODES = (0, 4, 8, 15)

def check(ok, msg):
    if not np.all(ok):
        raise AssertionError(msg)

def gather(col, perm):
    return col[np.arange(len(col))[:,None,None], perm]

def hist(grouped):
    return (grouped[...,None] == BINS).sum(axis=2, dtype=np.int32)

def costs(grouped):
    return ((hist(grouped).max(axis=3)-1)*W).sum(axis=(1,2))

def place(col, reference):
    """Direct full histogram + stable sort vs running peak + direct scatter."""
    b = len(col)
    idx = np.arange(b)
    h = np.zeros((b,16,4,8), dtype=np.int32)
    peak = np.ones((b,16,4), dtype=np.int32)
    n = np.zeros((b,16), dtype=np.int32)
    labels = np.empty((b,128), dtype=np.int32)
    result = np.empty((b,16,8), dtype=np.int32)
    for c in range(128):
        colour = col[:,c]
        next_count = 1+h[idx[:,None,None],LANES[None,:,None],STREAM,colour[:,None,:]]
        bound = np.maximum(h.max(axis=3),1) if reference else peak
        delta = ((next_count > bound)*W).sum(axis=2)
        # Key orders delta, bucket size, lane. Ignore full buckets.
        q = np.argmin(np.where(n==8, 0xffffffff, delta*256+n*16+LANES), axis=1)
        if reference:
            labels[:,c] = q
        else:
            result[idx,q,n[idx,q]] = c
            peak[idx,q] = np.maximum(peak[idx,q], next_count[idx,q])
        h[idx[:,None],q[:,None],STREAM,colour] += 1
        n[idx,q] += 1
    check(n==8, 'bucket count')
    if reference:
        result = np.argsort(labels,axis=1,kind='stable').reshape(b,16,8)
    return result

def exchange(col, perm, d):
    """For each disjoint pair, use the best strictly improving exchange."""
    b = len(col)
    lower = LANES[LANES < (LANES ^ d)]
    upper = lower ^ d
    g = gather(col, perm)
    x = g[:,lower]
    y = np.roll(g[:,upper], -3*d, axis=2)
    hx, hy = hist(x), hist(y)
    def score(a,b):
        return ((a.max(axis=-1)+b.max(axis=-1))*W).sum(axis=-1)
    old = score(hx,hy)
    changes = []
    for j in range(8):
        step = (y[:,:,j,:,None]==BINS).astype(np.int32)-(x[:,:,j,:,None]==BINS)
        changes.append(score(hx+step,hy-step)-old)
    changes = np.stack(changes,axis=-1)
    pick = changes.argmin(axis=-1)
    rows, cols = np.where(changes.min(axis=-1)<0)
    pos = pick[rows,cols]
    left = (rows,lower[cols],pos)
    right = (rows,upper[cols],(pos+3*d)&7)
    perm[left], perm[right] = perm[right].copy(), perm[left].copy()

def check_matrix(perm, a, b, expected):
    # A and B both use the identical permutation per 128 K elements.
    # Check signed and unsigned inputs separately. Accumulate in int32.
    p = perm.reshape(len(perm),128)
    check(np.sort(p,axis=1)==FULL, 'duplicate or missing column')
    rows = np.arange(len(perm))[:,None]
    actual = (a[rows,p].transpose(0,2,1) @ b[rows,p]).cumsum(axis=0,dtype=np.int32)
    check(actual==expected,'integer checkpoint mismatch')

def packed_one(c):
    """Scalar cross-check of the four packed histograms and the XOR lane schedule."""
    weights = (10,10,16,16)
    g, h = [[] for _ in LANES], [[0]*4 for _ in LANES]
    peak = [[1]*4 for _ in LANES]
    def nibmax(x):
        return max((x>>s)&15 for s in range(0,32,4))
    shifts = [[4*int(x) for x in row] for row in c]
    for pos, sh in enumerate(shifts):
        keys = []
        for q in range(16):
            if len(g[q])==8:
                continue
            increase = sum(weights[s] for s in range(4)
                           if ((h[q][s]>>sh[s])&15) + 1 > peak[q][s])
            keys.append((increase<<8) | (len(g[q])<<4) | q)
        winner = min(keys)&15
        g[winner].append(pos)
        for s in range(4):
            h[winner][s] += 1 << sh[s]
            peak[winner][s] = max(peak[winner][s], (h[winner][s]>>sh[s])&15)
    yield np.array(g)
    for d in range(1,16):
        # Compute both partners independently before committing any writes.
        choices = []
        for q in range(16):
            r = q^d
            best, op = 0, None
            for j in range(8):
                a = (j+(0 if q<r else 3*d))&7
                b = (j+(3*d if q<r else 0))&7
                col_a, col_b = g[q][a], g[r][b]
                new, delta = [], 0
                for s in range(4):
                    step = (1<<shifts[col_b][s]) - (1<<shifts[col_a][s])
                    val = h[q][s]+step
                    new.append(val)
                    delta += weights[s]*(nibmax(val)+nibmax(h[r][s]-step)
                                         -nibmax(h[q][s])-nibmax(h[r][s]))
                if delta<best:
                    best, op = delta, (a,col_b,new)
            choices.append(op)
        for q, op in enumerate(choices):
            if op is not None:
                a, gcol, h[q] = op
                g[q][a] = gcol
        yield np.array(g)

def case(rng, cols):
    b = len(cols)
    ref = place(cols,True)
    p = place(cols,False)
    check(ref==p,'order differs in mode 0')
    operands = []
    for lo in (-128,0):
        a = rng.integers(lo,lo+256,(b,128,3),dtype=np.int32)
        k = rng.integers(lo,lo+256,(b,128,5),dtype=np.int32)
        expected = (a.transpose(0,2,1) @ k).cumsum(axis=0,dtype=np.int32)
        operands.append((a,k,expected))
    prev = costs(gather(cols,ref))
    start = prev.copy()
    report = {}
    probes = [packed_one(x) for x in cols[:6]]
    for d in range(16):
        if d:
            exchange(cols,p,d)
        for i, run in enumerate(probes):
            check(next(run)==p[i], 'packed scalar / vector order mismatch')
        current = costs(gather(cols,p))
        check(current<=prev,'model cost increased')
        prev = current
        if d in MODES:
            for args in operands:
                check_matrix(p,*args)
            report[d] = dict(weighted_excess=int(current.sum()),
                             improved_blocks=int((current<start).sum()))
    return report

def main():
    rng = np.random.default_rng(5090)
    # 512 blocks = 65536 K, exactly one synthetic full-length data set.
    # The four independent colours model offsets modulo eight, not a pool trace.
    random = rng.integers(0,8,(512,128,4),dtype=np.int32)
    edge = np.stack([
        np.zeros((128,4),dtype=np.int32),
        np.full((128,4),7,dtype=np.int32),
        np.tile((FULL%8)[:,None],(1,4)),
        (FULL[:,None]//(1<<STREAM))%8,
        (FULL[:,None]+STREAM)%2,
        (FULL[:,None]>=np.array([1,31,64,127])).astype(np.int32),
    ])
    report = {'seed':5090,'blocks':len(random),'edges':len(edge),
              'synthetic':case(rng,random),'edge_cases':case(rng,edge)}
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
