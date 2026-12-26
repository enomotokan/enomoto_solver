"""前の形 (fjcap.jsonl の R) と直した形 (fjcap_j4.jsonl の J) の根の FJ の比べ。最後の FJ2 の行 (根の FJ) と、止めるまでの最後の暫定解。"""
import json, re
from pathlib import Path
D = Path(__file__).resolve().parent; load = lambda f, a: {r["problem"]: r for r in map(json.loads, open(D / f)) if r["arm"] == a}
R, J = load("fjcap.jsonl", "R"), load("fjcap_j4.jsonl", "J")
inc = lambda r: (re.search(r"new incumbent (\S+)", r["inc"][-1]) or [0, "?"])[1] if r["inc"] else "なし"
same = 0; print("| 問題 | 手数 前 / 後 | FJ2 の値 前 / 後 | 止まり方 前 / 後 | 秒 前 / 後 | 根までの暫定解 前 / 後 | 判定 |\n|---|---|---|---|---|---|---|")
for p, j in J.items():
    r = R[p]; a, b = r["rows"][-1], j["rows"][-1]; ia, ib = inc(r), inc(j)
    if a[0] == b[0] and a[4] == b[4] and ia == ib: same += 1; continue
    f = lambda v: float("inf") if v in ("なし", "?") else float(v); d = "同じ" if f(ia) == f(ib) and f(a[4]) == f(b[4]) else "良い" if (f(ib), f(b[4])) < (f(ia), f(a[4])) else "悪い"
    print("|", " | ".join([p, f"{a[0]} / {b[0]}", f"{a[4]} / {b[4]}", f"{a[5]} / {b[5]}", f"{a[6]} / {b[6]}", f"{ia} / {ib}", d]), "|")
print("手数・値・暫定解が全部同じ", same, "/", len(J), " 長い順の秒", sorted((float(j["rows"][-1][6]) for j in J.values()), reverse=True)[:8])
