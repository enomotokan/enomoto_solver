"""eff2.py のログの比べ: python3 eff2_ana.py > ana_eff2.md。時刻と手間以外が同じ行の並びの共通の先頭部分の、最後の行に着いた壁時計で比べる。
道筋が途中で分かれれば、そこまでで比べる。"""
import collections, gzip, json, os, re
PD = os.environ.get("PERFDIR", "/home/user/perf_w2"); R = collections.defaultdict(dict)
for r in map(json.loads, open("res_eff2.jsonl")): R[r["problem"]][r["arm"], r["rep"]] = r
def key(l):
    # 木の進みの行は、ノード数と LP の反復数だけを鍵にする
    m = re.search(r"nodes +(\d+) open.*lp_iters (\d+)", l)
    if m: return ("n", m[1], m[2])
    m = re.match(r"MIP: new incumbent (\S+) at node (\d+)", l)
    if m: return ("i", m[1], m[2])
    m = re.match(r"MIP: cut round (\d+): (\d+) cuts .*LP (\d+) iters", l)
    if m: return ("c", *m.groups())
    m = re.match(r"MIP: root LP (\S+) \((\d+) iters", l)
    return ("r", *m.groups()) if m else None
def load(p, a, k):
    o = {}
    for l in gzip.open(f"{PD}/eff2_{p}_{a}_{k}.log.gz", "rt"):
        t, x = l.rstrip("\n").split("\t", 1); q = key(x)
        if q and q not in o: o[q] = float(t)
    return o
print("| 問題 | 比べ | 着いた所 | 1 回目 前 → 後 (秒) | 2 回目 前 → 後 (秒) | 比 (幾何平均) | 250 秒のノード 前 / 後 |\n|---|---|---|---|---|---|---|")
for p, d in R.items():
    for a, b in (("before", "after"), ("before", "lb"), ("lb", "after")):
        if (a, 2) not in d or (b, 2) not in d: continue
        L = {(x, k): load(p, x, k) for x in (a, b) for k in (1, 2)}
        com = set.intersection(*(set(v) for v in L.values()))
        if not com: print(p, a, b, "共通の行なし"); continue
        q = max(com, key=lambda q: L[a, 1][q]); g = 1
        for k in (1, 2): g *= L[b, k][q] / L[a, k][q]
        N = {"before": "直し前", "lb": "lbskip だけ", "after": "直し後"}
        print(f"| {p} | {N[a]} → {N[b]} | {' '.join(q)} | {L[a,1][q]:.1f} → {L[b,1][q]:.1f} | {L[a,2][q]:.1f} → {L[b,2][q]:.1f} | {g ** .5:.2f} | {d[a,1]['nodes']}, {d[a,2]['nodes']} / {d[b,1]['nodes']}, {d[b,2]['nodes']} |")
