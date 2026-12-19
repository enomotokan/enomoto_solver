"""段 2 の表: python s2tab.py → 問題ごとに、15 形 (new-def と外す 14 形) の種 1〜3 の秒と、new-def に対する比 (ずらし 10 秒の幾何平均)、
段 1 の旧い既定の秒。「戻る」= 3 種とも new-def より速い (TL 同士は同じとみる) 形。新しい閾値は置かない。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
def load(pat):
    R = {}
    for f in sorted(glob.glob(str(D / pat))):
        for l in open(f):
            if l.strip():
                r = json.loads(l); k = (r["problem"], r["cfg"], r["seed"])
                if k not in R or r["result"].get("status") not in ("crash", "fetch_error"): R[k] = r
    return R
R1, R2 = load("res_s*.jsonl"), load("res2_s*.jsonl")
def t(r):
    st = str(r["result"].get("status") or "").lower()
    return min(r["result"].get("time") or TL, TL) if st in ("optimal", "infeasible") else TL
def f(x): return "TL" if x >= TL else f"{x:.0f}"
P = json.loads((D / "p2.json").read_text())
CF = sorted({c for _, c, _ in R2}, key=lambda c: (c != "new-def_t1", c))
summary = []
for p in P:
    print(f"\n### {p}\n")
    old = [R1.get((p, "old_t1", s)) for s in (1, 2, 3)]
    new1 = [R1.get((p, "new_t1", s)) for s in (1, 2, 3)]
    print(f"段 1: 旧い既定 {' / '.join(f(t(r)) if r else '—' for r in old)}、新しい既定 {' / '.join(f(t(r)) if r else '—' for r in new1)}\n")
    print("| 形 | 種 1 | 種 2 | 種 3 | 比 (対 new-def) | 戻る |")
    print("|---|---:|---:|---:|---:|---|")
    base = [R2.get((p, "new-def_t1", s)) for s in (1, 2, 3)]
    back = []
    for c in CF:
        rr = [R2.get((p, c, s)) for s in (1, 2, 3)]
        cells = [f(t(r)) if r else "—" for r in rr]
        lr, n, faster = 0.0, 0, 0
        for r, b in zip(rr, base):
            if r and b:
                lr += math.log((t(r) + SH) / (t(b) + SH)); n += 1; faster += t(r) < t(b)
        ratio = math.exp(lr / n) if n else float("nan")
        ok = c != "new-def_t1" and n == 3 and faster == 3
        if ok: back.append(c[4:-3])
        print(f"| {c[4:-3]} | {' | '.join(cells)} | {ratio:.2f} | {'○' if ok else ''} |")
    summary.append((p, back))
print("\n## 問題ごとの「外すと 3 種とも速くなる」形\n")
print("| 問題 | 戻る形 |")
print("|---|---|")
for p, b in summary: print(f"| {p} | {'・'.join(b) or '(なし)'} |")
