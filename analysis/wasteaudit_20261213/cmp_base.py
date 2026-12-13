"""直し入り (p58_<新>.jsonl・logs/<新>/) と直しを外した基準 (p58_<基>.jsonl・logs/<基>/) を、ノードの最初の LP の記録 (MEMBQ_DIAG・MEMBQ_PRE の
sub 0 の行) と解けた回の状態・目的値・ノード数で比べる (p58.py と同じ判定。最後の 1 行は時間切れで切れうるので除く)。
使い方 (作業木の根から): python cmp_base.py <新> <基>"""
import json, re, sys
from pathlib import Path
D = Path("analysis/det1t_20261208"); new, base = sys.argv[1], sys.argv[2]
def recs(n): return {json.loads(l)["problem"]: json.loads(l) for l in open(D / f"p58_{n}.jsonl")}
def seq(n, p, k=0):
    t = (D / "logs" / n / f"{p}.{k}.log").read_text().splitlines()
    return [re.sub(r"t [0-9.]+ ", "", l) for l in t if (l.startswith("MEMBQ_DIAG") or l.startswith("MEMBQ_PRE")) and " sub 0 " in l]
rn, rb = recs(new), recs(base); ok = bad = 0
for p in rn:
    if p not in rb: continue
    a, b = seq(new, p), seq(base, p); n = min(len(a), len(b))
    first = next((i for i in range(n) if a[i] != b[i]), None)
    solved = rn[p]["status"][0] == "optimal" and rb[p]["status"][0] == "optimal"
    same = (first is None or first >= n - 1) and (not solved or rn[p]["nodes"][0] == rb[p]["nodes"][0])
    ok += same; bad += not same
    if not same: print(f"{p}: 食い違い 行 {first}/{n} ノード {rn[p]['nodes'][0]} / {rb[p]['nodes'][0]} 状態 {rn[p]['status'][0]} / {rb[p]['status'][0]}")
print(f"一致 {ok} / {ok + bad}")
