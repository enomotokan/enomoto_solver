"""res.jsonl の表: python3 tab.py [スレッド] [結果のファイル] [腕,...]。解けた問題は秒、時間切れは 解 / 下界 / 差% / 節点。前処理が同じで省いた腕は「=同じ腕」"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; T = int(sys.argv[1]) if len(sys.argv) > 1 else 1; F = sys.argv[2] if len(sys.argv) > 2 else "res.jsonl"
pre = {(r["p"], r["a"]): r for r in map(json.loads, open(D / "pre4.jsonl"))}
R = {(r["problem"], r["tag"]): r["result"] for r in map(json.loads, open(D / F)) if r["threads"] == T}
def c(r):
    if r["status"] == "optimal": return f"{r['time']:.1f} 秒"
    o, b = r.get("objective"), r.get("bound")
    g = lambda v: "なし" if v is None else f"{v:.7g}"
    return f"{g(o)} / {g(b)}" + (f" / {abs(o - b) / max(abs(o), 1e-9) * 100:.1f}%" if o is not None and b is not None else "") + f" ({r.get('nodes')})"
key = lambda p, a: json.dumps([pre[p, a]["pre"] and pre[p, a]["pre"][1:], pre[p, a]["P"]]) if (p, a) in pre else a
A = sys.argv[3].split(",") if len(sys.argv) > 3 else ["def", "pgd", "nbr", "both"]
print("| 問題 | " + " | ".join(A) + " |\n" + "|---" * (len(A) + 1) + "|")
for p in sorted({p for p, _ in R}):
    row = []
    for a in A:
        if (p, a) in R: row.append(c(R[p, a])); continue
        s = next((b for b in A if (p, b) in R and key(p, b) == key(p, a)), None)
        row.append(f"={s}" if s else "-")
    print(f"| {p} | " + " | ".join(row) + " |")
