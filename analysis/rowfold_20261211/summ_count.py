"""c240.jsonl から、畳める問題と縮み・ROWSYMH の G_row との比較を数える。"""
import json, re, sys
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else 'c240.jsonl')]
out = []
for r in rows:
    eq = tu = rs = None
    for k in r['keep']:
        if eq is None and 'ROWFOLD eq:' in k:
            m = re.search(r'n (\d+) -> (\d+), m (\d+) -> (\d+)', k)
            if m: eq = tuple(map(int, m.groups()))
        if tu is None and 'ROWFOLD tu:' in k and 'no fold' not in k:
            m = re.search(r'n (\d+) -> (\d+)', k)
            if m: tu = tuple(map(int, m.groups()))
        if rs is None and 'ROWSYMH presolved' in k:
            g = re.search(r'G \d+ generators, (\d+) moved', k)
            gr = re.search(r'G_row \d+ generators, (\d+) moved', k)
            if g and gr: rs = (int(g.group(1)), int(gr.group(1)))
    out.append(dict(p=r['p'], eq=eq, tu=tu, rs=rs))
n_eq = [o for o in out if o['eq']]
n_tu = [o for o in out if o['tu']]
rs51 = [o for o in out if o['rs'] and o['rs'][1] > o['rs'][0]]
print(f"問題 {len(out)}; eq で畳める {len(n_eq)}; tu で畳める {len(n_tu)}; G_row>G {len(rs51)}")
for th in (0.9, 0.7, 0.5):
    print(f"  eq 列比 <= {th}: {sum(1 for o in n_eq if o['eq'][1] <= th*o['eq'][0])}")
both = [o for o in rs51 if o['eq']]
print(f"G_row>G かつ eq で畳める {len(both)}")
if '-v' in sys.argv:
    for o in out:
        if o['eq'] or (o['rs'] and o['rs'][1] > o['rs'][0]):
            print(o['p'], o['eq'], o['tu'], o['rs'])
json.dump(out, open('c240_summ.json', 'w'), indent=0)
