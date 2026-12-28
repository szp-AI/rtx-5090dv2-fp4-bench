"""Exhaust the old c8x64 row constraints, including all possible primers."""
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess


def need(ok, why):
    if not ok:
        raise ValueError(why)


def cells(bits):
    # The low 128 cells are (position mod 8, four bits ending here).
    # The high 128 are (position mod 4, five bits ending here).
    mask=0
    for j in range(16):
        mask |= 1 << (16*(j%8)+int(bits[j+1:j+5],2))
        mask |= 1 << (128+32*(j%4)+int(bits[j:j+5],2))
    return mask


def indices(mask):
    while mask:
        bit=mask & -mask
        yield bit.bit_length()-1
        mask ^= bit


def enumerate_sets():
    scores=0
    words=[]
    masks=[]
    by=[0]*256
    for chosen in combinations(range(16),8):
        if sum(chosen)!=60:
            continue
        scores+=1
        seq=''.join('1' if j in chosen else '0' for j in range(16))
        for k in range(16):
            row=f'{k:04b}'+seq
            m=cells(row)
            if m.bit_count()!=32:
                continue
            for j in indices(m):
                by[j]|=1<<len(words)
            words.append(row)
            masks.append(m)
    conflicts=[]
    for m in masks:
        mask=0
        for j in indices(m):
            mask|=by[j]
        conflicts.append(mask)

    def solve(allowed,uncovered,selected):
        if not uncovered:
            need(len(selected)==8,'cover size')
            yield sorted(selected)
            return
        # Every solution covers this cell exactly once. Branch on the
        # sparsest available column. Keep distinct equal-mask rows.
        bucket=min((allowed&by[j] for j in indices(uncovered)), key=int.bit_count)
        for i in indices(bucket):
            yield from solve(allowed & ~conflicts[i], uncovered ^ masks[i], selected+[words[i]])

    sets=list(solve((1<<len(words))-1,(1<<256)-1,[]))
    distinct=set(row for group in sets for row in group)
    balanced=sum(all(sum(row[j]=='1' for row in group)==4 for j in range(4,20)) for group in sets)
    repeats=[sum(row[i]==row[i+8] for group in sets for row in group) for i in range(12)]
    unique=sorted(' '.join(group) for group in sets)
    need(len(unique)==len(set(unique)) and len(sets)>0,'enumeration')
    need(not any(repeats) and len(distinct)==16,'lag-eight property')
    for row in distinct:
        s=row[:4]
        need(row==s+s+s.translate(str.maketrans('01','10'))*2+s,'row family')
    return dict(score_rows=scores,raw_rows=scores*16,candidate_rows=len(words),
                distinct_candidate_masks=len(set(masks)),unordered_solutions=len(sets),
                balanced_columns_solutions=balanced,distinct_solution_rows=len(distinct),
                lag8_same_counts_pos4_to15=repeats,
                sha256=sha256(('\n'.join(unique)+'\n').encode('ascii')).hexdigest())


if __name__=='__main__':
    data=enumerate_sets()
    other=json.loads(subprocess.check_output(['node',Path(__file__).with_name('cover_check.cjs')],timeout=60))
    need(data=={k:other[k] for k in data},'independent enumeration')
    print(json.dumps(data,indent=2))
