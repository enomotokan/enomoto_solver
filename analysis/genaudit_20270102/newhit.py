"""試作の切り替えを入れた前処理で新しく当たった問題: python3 newhit.py <元の dump.jsonl> <試作の dump.jsonl>。列・行は書き出した MPS の大きさ (<場所>/<問題>.mps の隣の dump と同じ場所)"""
import json, re, sys
from pathlib import Path
H = set(json.load(open(Path(__file__).resolve().parent / "hold100.json"))["sel"]); r = lambda f: {(d := json.loads(l))["p"]: d for l in open(f)}; A, B = r(sys.argv[1]), r(sys.argv[2])
g = lambda d, e: sum(int(m[1]) for l in d["log"] for m in [re.search(e, l)] if m)
def size(f, p):
    f = Path(f).parent / f"{p}.mps"
    if not f.exists(): return None
    m = z = 0; c = set(); s = None
    for l in open(f):
        if l[0] != " ": s = l.split()[0]; continue
        if s == "ROWS": m += 1
        if s == "ROWS" and l.split()[0] == "N": o = l.split()[1]
        if s == "COLUMNS" and "MARKER" not in l:
            t = l.split(); k = sum(x != o for x in t[1::2]); z += k
            if k: c.add(t[0])
    return m - 1, len(c), z
for k, e in {"DUALAGG 式": r"DUALAGG: (\d+) col", "DUALAGG 固定": r"DUALAGG: .*binary, (\d+) fixed", "INTPROBE": r"INTPROBE a: .*?tightened (\d+),", "PAIRROW 組": r"PAIRROW: .*pairs (\d+)", "PAIRROW 同値": r"PAIRROW: .*equivalences (\d+)", "PAIRROW 固定": r"PAIRROW: .*fixings (\d+)"}.items():
    t = [(p, g(A[p], e), g(B[p], e)) for p in B if p in A]; t = [x for x in t if x[1] != x[2]]; print(f"\n{k}: 変わった {len(t)} 問、前が 0 の {sum(x[1] == 0 for x in t)} 問")
    for p, a, b in sorted(t, key=lambda x: x[1] - x[2]): print(f"  {p:30s} {'新' if p in H else '256'} {a} → {b}  行・行に出る列・非零 {size(sys.argv[1], p)} → {size(sys.argv[2], p)}")
