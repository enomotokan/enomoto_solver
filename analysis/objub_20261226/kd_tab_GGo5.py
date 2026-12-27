"""小さい候補の確かめ (HEAD5 の依頼、2026-12-27) の表。res_kd_GGo5.jsonl を読み、問題 × 並び (×1・q1・q2) ごとに既定・x・kco・k3 の秒 (時間切れは解/下界) と、
k3 のログで k (前処理のかけ直し) が働いた回数と見送った回数、c の再スタート・o のやり直しの回数を出す。比は (秒+1) の幾何平均 (時間切れは 300 秒として)。
使い方: python3 kd_tab_GGo5.py [res]"""
import gzip, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_kd_GGo5.jsonl")]
A = ["def", "x", "kco", "k3"]; by = {(r["tag"][2:-3], r["problem"]): r for r in R}
P = list(dict.fromkeys(r["problem"].split("__")[0] for r in R))
def cell(r):
    s = r["result"]
    if s["status"] == "optimal": return f"{s['time']:.1f}"
    if s["status"] == "time_limit": return f"TL {s.get('objective')!s:.8}/{s.get('bound')!s:.8}"
    return s["status"]
def cnt(a, q):
    f = L / f"kd{a}_1T_{q}_s1.log.gz"
    if not f.exists(): return "-"
    t = gzip.open(f, "rt").read()
    k = t.count("presolving again with the bound on the objective"); kn = t.count("after the presolve") - k
    c = t.count("; restart\n"); o = t.count("OBJUB o: solving again")
    return f"k{k}/{kn} c{c} o{o}"
sec = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else 300.0
print("| 問題 | " + " | ".join(A) + " | k3 の働き | kco の働き |"); print("|" + "---|" * (len(A) + 3))
lr = {a: [] for a in A[1:]}
for v in ["", "__q1", "__q2"]:
    for p in P:
        q = p + v
        if ("def", q) not in by: continue
        print(f"| {q} | " + " | ".join(cell(by[(a, q)]) if (a, q) in by else "-" for a in A) + f" | {cnt('k3', q)} | {cnt('kco', q)} |")
        for a in A[1:]:
            if (a, q) in by and by[("def", q)]["result"]["status"] in ("optimal", "time_limit"):
                lr[a].append(math.log((sec(by[(a, q)]) + 1) / (sec(by[("def", q)]) + 1)))
print()
for a, v in lr.items():
    if v: print(f"{a}: 既定比 {math.exp(sum(v) / len(v)):.3f} ({len(v)} 組)")
