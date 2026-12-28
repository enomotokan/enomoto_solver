"""core と当方の木の下界の時系列を並べる: python cross.py res1.jsonl
CP-SAT の `#Bound` の行のうち部品名に core を含むものが出した下界 (最小化形) と、当方の木の下界 (ログの進み行の lb と、根の LP・カット後の値、
返した下界) を比べ、CP-SAT の core の下界が「その時刻の当方の下界」「当方の最後の下界」を初めて越えた秒を出す。
4 ワーカーの走では core も他のワーカーの解・節を使うので、core だけの 1 ワーカーの腕 (cpx.py の core1) と合わせて読む。"""
import gzip, json, re, sys
from pathlib import Path
L = Path(__file__).resolve().parent / "logs"
R = {}
for r in map(json.loads, open(sys.argv[1])):
    R.setdefault(r["problem"], {})[r["solver"]] = r["result"]


def tree(p, mx):
    """当方の下界の時系列 (最小化形)。根の LP・カットの値は、出た行の秒を使う"""
    v = []; txt = gzip.open(L / f"ours_{p}_s1.log.gz", "rt").read()
    for l in txt.splitlines():
        m = re.match(r"MIP:\s+([0-9.]+)s nodes.* lb (\S+) ub", l)
        if m: v.append((float(m[1]), float(m[2]))); continue
        m = re.match(r"MIP: root LP (-?[0-9.]+e?-?\d*) \(\d+ iters, ([0-9.]+)s\)", l)
        if m: v.append((float(m[2]), float(m[1])))
    return [(t, b) for t, b in v if abs(b) < 1e30]


def core(B, mx, who="core"):
    out = []
    for t, lo, up, w in B:
        s = up if mx else lo
        if s in ("", "inf", "-inf"): continue
        out.append((t, -float(s) if mx else float(s), w))
    return out


n = 0
for p, d in R.items():
    if "ours" not in d or "cpsat" not in d: continue
    o, c = d["ours"], d["cpsat"]
    mx = c.get("objective") is not None and c.get("bound") is not None and (c["bound"] > c["objective"] + 1e-9 or (o.get("objective") is not None and o.get("bound") is not None and o["bound"] > o["objective"] + 1e-9))
    T = tree(p, mx); s = -1 if mx else 1
    last = o["bound"] * s if o.get("bound") is not None else None
    B = core(c.get("bounds") or [], mx); K = [b for b in B if "core" in b[2]]
    at = lambda t: max([b for u, b in T if u <= t] or [float("-inf")])
    now = next((b for b in K if b[1] > at(b[0]) + 1e-6), None)
    fin = next((b for b in K if last is not None and b[1] > last + 1e-6), None)
    n += fin is not None
    print(f"{p:26s} 当方の最後 {s * last if last is not None else None} ({o.get('time'):.0f}s {o.get('status')}) | core の行 {len(K)}/{len(B)} 最後の core {s * K[-1][1] if K else '-'} | "
          f"その時刻の当方を越えた {f'{now[0]:.1f}s' if now else '無し'} | 当方の最後を越えた {f'{fin[0]:.1f}s' if fin else '無し'} | CP-SAT {c.get('status')} 下界 {c.get('bound')} {c.get('time'):.0f}s")
print("当方の最後の下界を core が越えた問題:", n)
