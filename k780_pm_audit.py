"""CPU-only replay of the PM archive. Python 3.10+ with NumPy. Never starts CUDA."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
TAGS = ('upstream', 'watch16', 'int8', 'fp4', 'h16', 'h32', 'scalar')
OPS = dict(zip(TAGS, (8192, 8192, 8192, 32768, 4096, 4096, 0)))
COMMON = ['sm__cycles_elapsed.sum', 'sm__cycles_active.sum',
          'l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld.sum',
          'sm__pipe_tensor_subpipe_imma_cycles_active_realtime.sum']
EXTRA = {'count': ['sm__inst_executed_pipe_tensor.sum'],
         'pipe': ['sm__pipe_tensor_cycles_active.sum'],
         'eligible': ['smsp__warps_eligible.sum'],
         'issue': ['sm__issue_active.sum', 'sm__inst_issued.sum']}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def normalize(obj):
    """Archive this run. The first sample has an unusable start timestamp in every launch."""
    need('error' not in obj and not obj['skipped'], 'incomplete capture')
    out = {k: obj[k] for k in ('cupti', 'expected', 'inputs')}
    out.update(schema='relative-pm-v1', captures={})
    for group, pack in obj['captures'].items():
        need(not pack['errors'], 'inspect collection errors before exporting')
        rows = []
        for src in pack['rows']:
            x = {k: src[k] for k in ('rep', 'tag', 'grid', 'warps', 'period', 'ms', 'marker',
                                     'limit', 'capacity', 'bytes_asked', 'overflow', 'reason',
                                     'completed', 'populated')}
            pm = src['pm']
            need(len(pm) == src['completed'], 'record count')
            need(pm[0][0] == 0 and pm[0][1] == pm[1][0] < 0, 'first-sample convention changed')
            need(src['marker_offset'] is None, 'inspect time origins on the new device')
            # Keep only the first bin's Tensor count for accounting. Never use it for rates.
            if group == 'count':
                x['excluded_tensor'] = pm[0][6]
            base = pm[1][0]
            # Python integers, not float64: subtract before conversion to preserve nanoseconds.
            x['pm'] = [[l-base, r-base, *v] for l, r, *v in pm[1:]]
            rows.append(x)
        out['captures'][group] = dict(metrics=pack['metrics'], rows=rows)
    return out


def check(obj):
    need(obj['schema'] == 'relative-pm-v1', 'wrong archive format')
    need(set(obj['captures']) == set(EXTRA), 'metric groups')
    samples = total = exact = 0
    for group, pack in obj['captures'].items():
        need(pack['metrics'] == COMMON + EXTRA[group], 'counter selection')
        wanted = {(r, t, g) for r in range(3 if group == 'count' else 2)
                  for t in TAGS for g in ([170, 34] if t == 'watch16' else [170])}
        for x in pack['rows']:
            t, g = x['tag'], x['grid']
            wanted.remove((x['rep'], t, g))
            need(x['warps'] == 8 and x['limit'] == 400, 'launch or power setting')
            need(x['overflow'] == 0 and x['reason'] == 2, 'incomplete decode')
            a = np.asarray(x['pm'], float)
            n = x['completed']
            need(n == x['populated'] == len(a)+1 and n < x['capacity'], 'unexpected length')
            need(0 < x['bytes_asked'][str(x['capacity'])] <= 96*1024*1024, 'allocation')
            need(a.shape[1] == 2+len(pack['metrics']) and np.isfinite(a).all(), 'values')
            need(a[0, 0] == 0 and (a[1:, 0] == a[:-1, 1]).all(), 'time gaps')
            need((a[:, 2] > 0).all() and (a[:, 2] >= a[:, 3]).all(), 'SM cycles')
            need((a[:, 2:] >= 0).all(), 'negative metric')
            need(np.max(abs(a[:, 1]-a[:, 0]-x['period'])) <= 64, 'sampling period')
            if group == 'count':
                expected = {'upstream': 891289600, 'watch16': 891289600,
                            'scalar': 0}.get(t, 356515840)
                need(a[:, 6].sum()+x['excluded_tensor'] == expected, 'instruction total')
                if g == 170:
                    need(x['excluded_tensor'] == 0, 'missing work at start')
                exact += int(a[:, 6].sum() == expected)
            m = x['marker']
            need((t == 'upstream') == (m is None), 'marker type')
            if m:
                d = np.asarray(m['ns'])
                shape = (1360, 32) if t == 'watch16' else (170, 128)
                need(d.shape == shape and d.min() > 0, 'marker lengths')
                need(len(m['start']) == len(m['sm']) == len(d) and min(m['start']) == 0, 'markers')
                need(len(set(m['sm'])) == g and m['sm'] == m['sm'][:g]*(len(d)//g), 'placement')
                start = np.asarray(m['start'])
                last = start + d.sum(axis=1)
                need(np.all(last[:-g] <= start[g:]) and max(last) <= x['ms']*1e6, 'marker order')
            total += 1
            samples += len(a)
        need(not wanted, 'missing launch')
    print(f'{total} launches, {samples} timed bins. Tensor totals exact after exclusion {exact}/24.')
    print('All 21 full-grid count launches match. Including excluded counts only for totals: 24/24.')


def axis(x):
    """Estimate onset from SM activity alone, never from Tensor counts or slow markers."""
    need(x['grid'] == 170, 'full grid required')
    a = np.asarray(x['pm'], float)
    f = a[:, 3] / a[:, 2]
    j = np.flatnonzero(f >= .99)[0]
    before = slice(max(0, j-2), j)
    onset = a[j, 0] - np.sum(f[before] * (a[before, 1]-a[before, 0]))
    return a, a[:, :2].mean(axis=1)-onset, f, onset


def metrics(x, group, shift=0, cutoff=.99, late=1500000):
    a, t, f, _ = axis(x)
    t = t-shift
    masks = [(t >= 80000) & (t < 350000), t >= late]
    result = []
    for mask in masks:
        b = a[mask & (f >= cutoff)]
        need(len(b) >= 8, 'not enough data')
        med = np.median
        row = [med(b[:, 6] / b[:, 3])]
        if group == 'count':
            dt = b[:, 1]-b[:, 0]
            row.extend([med(b[:, 5] / b[:, 3]), med(b[:, 2] / (170*dt)),
                        med(b[:, 6] * OPS[x['tag']] / (dt*1000)),
                        b[:, 6].sum()/b[:, 3].sum(), b[:, 4].sum()/max(1, b[:, 6].sum())])
        if group == 'issue':
            row.append(med(b[:, 7] / b[:, 3]))
        result.append(row)
    return np.array(result).T


def marked(x):
    a, t, f, onset = axis(x)
    m = x['marker']
    d = np.array(m['ns'])
    left = np.array(m['start'])[:, None]+onset
    end = left+np.cumsum(d, axis=1)
    start = end-d
    keep = (a[:, 0] >= left[:170].max()) & (a[:, 1] <= end[-170:, -1].min()) & (f >= .99)
    mid = a[keep, :2].mean(axis=1)
    slow = np.zeros(len(mid))
    threshold = 1.5*np.median(d)
    for i in range(170):
        l, r = start[i::170].ravel(), end[i::170].ravel()
        j = np.searchsorted(r, mid, side='right')
        slow += (l[j] <= mid) & (r[j]-l[j] > threshold)
    return t[keep], slow/170, a[keep, 6]/a[keep, 3]


def shifted(t, slow, rate, shift):
    target = t+shift
    idx = np.flatnonzero((target >= t[0]) & (target <= t[-1]))
    tt = target[idx]
    j = np.searchsorted(t, tt)
    j -= abs(t[j-1]-tt) < abs(t[j]-tt)
    ok = abs(t[j]-tt) < 9000
    return np.corrcoef(slow[j[ok]], rate[idx[ok]])[0, 1]


def sustained(x):
    # Fixed-width rolling windows in the original unfiltered wall time.
    a, _, _, _ = axis(x)
    unit = OPS[x['tag']]
    threshold = 3352 if x['tag'] == 'fp4' else 800
    def rate(n):
        w = np.ones(n)
        dt = a[n-1:, 1]-a[:len(a)-n+1, 0]
        return (np.convolve(a[:, 6], w, mode='valid') * unit / (dt*1000)), dt
    fast = rate(1)[0] >= threshold
    change = np.flatnonzero(np.diff(np.r_[False, fast, False].astype(int))).reshape(-1, 2)
    runs = [a[j-1, 1]-a[i, 0] for i, j in change]
    maxima = []
    for size in (32, 63, 125, 250):
        w, dt = rate(size)
        maxima.append(w.max())
    # Every nominal 1, 2 or 4 ms interval in the retained trace can touch
    # at most ceil(duration / min_bin_width) + 1 positive-width bins.
    width = int((a[:, 1]-a[:, 0]).min())
    need(width >= 16000, 'width assumption')
    bounds = []
    for ms in (1, 2, 4):
        n = (ms*1000000+width-1)//width+1
        peak = np.convolve(a[:, 6], np.ones(n), mode='valid').max()
        # Check the same maximum using independent integer prefix sums.
        c = np.r_[0, a[:, 6].astype(np.int64).cumsum()]
        need(peak == (c[n:]-c[:-n]).max(), 'window verification')
        bounds.append(peak*unit/(1e9*ms))
    return [max(runs, default=0)/1000]+maxima+bounds


def report(obj):
    print('Pairs are early / late medians across launches. Count fields:')
    print('Tensor/active, IMMA/active, GHz proxy, window TOPS, pooled Tensor/active, conflicts/Tensor.')
    print('Other groups: pipe/active, eligible/active, issue_active/active and inst_issued/active.')
    for tag in TAGS:
        print(tag)
        for name, pack in obj['captures'].items():
            runs = [x for x in pack['rows'] if x['grid'] == 170 and x['tag'] == tag]
            pairs = np.median([metrics(x, name) for x in runs], axis=0)
            print(' ', name, ' '.join(f'{l:.5f}/{r:.5f}' for l, r in pairs))
            if name != 'count' or tag == 'scalar':
                continue
            cases = [(0,.99,1500000), (-32000,.99,1500000), (32000,.99,1500000),
                     (0,.95,1500000), (0,.999,1500000), (0,.99,1000000), (0,.99,2000000)]
            drops = []
            for args in cases:
                early, late = np.median([metrics(x, name, *args)[0] for x in runs], axis=0)
                drops.append(100*(1-late/early))
            print('  change (drop %) and sensitivity range', np.round([drops[0], min(drops), max(drops)], 3))
            if tag in ('int8', 'watch16', 'fp4', 'h16'):
                for x in runs:
                    t, s, r = marked(x)
                    late = t >= 1500000
                    print('  r at 0, -500us, +500us, late only', x['rep'], np.round(
                        [shifted(t, s, r, k) for k in (0, -500000, 500000)] +
                        [np.corrcoef(s[late], r[late])[0, 1]], 3))


    print('Max consecutive above threshold (us), best 32/63/125/250 bins, upper at 1/2/4 ms')
    for tag in ('upstream', 'watch16', 'int8', 'fp4'):
        rows = [sustained(x) for x in obj['captures']['count']['rows']
                if x['grid'] == 170 and x['tag'] == tag]
        print(tag, np.round(np.max(rows, axis=0), 4))


def plot(obj, path):
    """No smoothing. Gaps in the active-cycle filter break the line."""
    art = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="838" viewBox="0 0 1080 838">',
           '<title>Tensor instructions per active SM cycle on one RTX 5090 D v2</title>',
           '<rect width="1080" height="838" fill="#ffffff"/>',
           '<g font-family="Arial,Helvetica,sans-serif" fill="#132d45">']
    def label(x, y, s, fs=15, bold=400, anchor='start', color='#132d45'):
        art.append(f'<text x="{x}" y="{y}" font-size="{fs}" font-weight="{bold}" '
                   f'text-anchor="{anchor}" fill="{color}">{s}</text>')
    label(36, 44, 'Tensor instructions per active SM cycle', 30, 700)
    label(37, 76, 'RTX 5090 D v2    /    400 W limit    /    170 blocks    /    8 warps per block    /    3 launches per row', 17)
    label(37, 116, 'WORKLOAD', 13, 700)
    label(250, 116, '0.08–0.35 ms', 14, 700, color='#146258')
    label(522, 116, 'From 1.5 ms', 14, 700, color='#3d5c8c')
    label(964, 116, 'RATE DROP', 13, 700, 'middle')
    rows = obj['captures']['count']['rows']
    for i, (tag, title, note) in enumerate([
            ('upstream', 'K780', 'Uninstrumented'),
            ('int8', 'INT8', 'INT32 accumulator'),
            ('fp4', 'Sparse FP4', 'Block scaled'),
            ('h16', 'FP16 input', 'FP16 accumulator'),
            ('h32', 'FP16 input', 'FP32 accumulator')]):
        y = 132+117*i
        def pos(ms):
            return 210+168*ms
        for l, r, fill in [(0, 4, '#f7f9fc'), (.08, .35, '#d7f3ec'), (1.5, 4, '#e9f0fc')]:
            art.append(f'<rect x="{pos(l)}" y="{y}" width="{pos(r)-pos(l)}" height="97" fill="{fill}"/>')
        label(36, y+41, title, 19, 700)
        label(36, y+64, note, 13, color='#526579')
        for ms in range(5):
            art.append(f'<path d="M{pos(ms)} {y}v97" stroke="#d6deeb"/>')
            if i == 4:
                label(pos(ms), y+118, str(ms), 14, anchor='middle')
        for tick in (0, .125, .25):
            h = y+97-tick*360
            label(199, h+4, str(tick).lstrip('0') or '0', 12, anchor='end', color='#526579')
            art.append(f'<path d="M210 {h}h672" stroke="#ccd6e4" stroke-dasharray="4 5"/>')
        runs = [r for r in rows if r['grid'] == 170 and r['tag'] == tag]
        for x in runs:
            a, t, f, _ = axis(x)
            ok = (t >= 0) & (t <= 4e6) & (f >= .99)
            seg = np.flatnonzero(ok)
            for idx in np.split(seg, np.flatnonzero(np.diff(seg) > 1)+1):
                if not len(idx):
                    continue
                px = [f'{pos(t[j]/1e6):.1f},{y+97-a[j,6]/a[j,3]*360:.1f}' for j in idx]
                if len(px) == 1:
                    px.append(px[0])
                points = ' '.join(px)
                art.append(f'<polyline fill="none" stroke="#125987" stroke-width="1.8" '
                           f'stroke-opacity="0.56" stroke-linecap="round" points="{points}"/>')
        e, l = np.median([metrics(x, 'count')[0] for x in runs], axis=0)
        label(964, y+43, f'{100*(1-l/e):.1f}%', 24, 700, 'middle')
        label(964, y+66, f'{e:.3f} → {l:.3f}', 14, 400, 'middle')
    label(546, 749, 'Time after estimated onset (ms)', 16, 700, 'middle')
    label(36, 789, 'Each trace shows the first 4 ms. Gaps occur below 99% SM activity. Period ≈ 16 µs. No smoothing.', 15)
    label(36, 814, 'Right column uses all retained windows in each phase, including time after 4 ms. These are instruction rates, not hashrates.', 15)
    art.append('</g></svg>')
    with path.open('x', encoding='utf-8', newline='\n') as fp:
        fp.write('\n'.join(art)+'\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive', type=Path, nargs='?', default=ROOT/'k780_pm.json.gz')
    p.add_argument('--export', type=Path, help='normalize local input into a new archive of this schema')
    p.add_argument('--plot', type=Path, help='write the comparison figure to a new SVG')
    a = p.parse_args()
    data = a.archive.read_bytes()
    print('input SHA256', hashlib.sha256(data).hexdigest())
    obj = json.loads(gzip.decompress(data))
    if a.export:
        obj = normalize(obj)
    check(obj)
    report(obj)
    if a.export:
        raw = json.dumps(obj, separators=(',', ':'), allow_nan=False).encode('ascii')
        with a.export.open('xb') as f:
            f.write(gzip.compress(raw, compresslevel=6, mtime=0))
    if a.plot:
        plot(obj, a.plot)


if __name__ == '__main__':
    main()
