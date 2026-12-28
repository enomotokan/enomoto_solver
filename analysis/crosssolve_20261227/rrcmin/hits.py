"""下限 0 で走った固定率 0.3 未満の根の被約費用のサブ MIP の本数と当たり: python3 hits.py (ログは ../../removeC_20261224/logs、コミットしない)
走った = 固定率 < 0.3 の行の後で P2RRC などで飛ばされなかったもの。当たり = 直後の [root reduced cost] の new incumbent (暫定解を良くした)。
最適 = その値が、その走りの終わりの値と同じ (解けた走りだけ)。このサブ MIP は大域の下界を変えない (解だけを返す)。"""
import gzip, json, re, glob
from collections import defaultdict
L = "../../removeC_20261224/logs/"; fin = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in map(json.loads, open("res.jsonl"))}
T = {}
for t in ("t1", "t4"):
    for (tag, p, s), r in fin.items():
        if tag != "rrc_z_" + t: continue
        c = T.setdefault((t, p), [0, 0, 0, 0, set()]); low = None; hit = False; prev = None; run = 0
        for l in gzip.open(f"{L}{tag}_{p}_s{s}.log.gz", "rt"):
            m = re.search(r"root reduced cost: .*fixing rate ([\d.]+)", l)
            if m:
                low = float(m[1]) < 0.295; hit = False
                if low: c[0] += 1; run = 1; c[4].add(m[1])
            elif low and "root reduced cost: skipped (P2RRC" in l: c[0] -= 1; c[3] += 1; low = None
            elif low and "new incumbent" in l and "[root reduced cost]" in l:
                v = float(l.split("new incumbent ")[1].split()[0])
                if not hit: c[1] += 1; hit = True
                last = v
                if r["status"] == "optimal" and abs(v - r["objective"]) <= 1e-6 * max(1, abs(v)): c[2] += 1; low = None
print("| スレッド | 問題 | 固定率 | 走った | 解を良くした | 最適解を出した | P2RRC で飛ばした |\n|---|---|---|---|---|---|---|")
for (t, p), c in sorted(T.items()):
    if c[0] + c[3]: print(f"| {t[1]}T | {p} | {'・'.join(sorted(c[4]))} | {c[0]} | {c[1]} | {c[2]} | {c[3]} |")
for t in ("t1", "t4"):
    V = [(p, c) for (u, p), c in T.items() if u == t]
    print(t, "走った", sum(c[0] for _, c in V), "当たり", sum(c[1] for _, c in V), "最適", sum(c[2] for _, c in V), "当たりの出た元の問題", sorted({p.split("__")[0] for p, c in V if c[1]}), "最適の出た元の問題", sorted({p.split("__")[0] for p, c in V if c[2]}))
