"""kql3h (1T) が既定と同じ道筋かを見る (WIDECOEF・HEAD5 の依頼、2026-12-28、02e4c73de4)。
res_kl_GGo5.jsonl の klkql3h_1T と kndef_1T を組にし、暫定解の列 (値@ノード)・ノード数・最後の解・下界を比べる。
時間切れは止まる時刻でノード数がずれるので、暫定解の列は短い方の長さまでを比べる。k のかけ直しが働いた組は別に印をつける。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(D / "res_kl_GGo5.jsonl"))}
def inc(tag, q):
    x = gzip.open(L / f"{tag}_{q}_s1.log.gz", "rt").read()
    return re.findall(r"new incumbent (\S+) at node (\d+)", x), x.count("presolving again with the bound on the objective") > 0
print("| 問題 | k | 既定 結果・ノード | kql3h 結果・ノード | 暫定解の列 |"); print("|---|---|---|---|---|")
for (t, q), b in R.items():
    if t != "klkql3h_1T" or ("kndef_1T", q) not in R: continue
    a = R[("kndef_1T", q)]; ia, _ = inc("kndef_1T", q); ib, k = inc(t, q)
    n = min(len(ia), len(ib)); same = ia[:n] == ib[:n]
    sa, sb = a["result"], b["result"]
    opt = sa["status"] == sb["status"] == "optimal"
    v = "同じ" if same and (not opt or sa["nodes"] == sb["nodes"]) and len(ia) == len(ib) or same and not opt else "違う"
    if not same:
        j = next(i for i in range(n) if ia[i] != ib[i]) if any(ia[i] != ib[i] for i in range(n)) else n
        v = f"違う ({j} 番目: {ia[j] if j < len(ia) else '-'} / {ib[j] if j < len(ib) else '-'})"
    f = lambda s: f"{s['status'][:3]} {s.get('objective')!s:.8}/{s.get('bound')!s:.8} n{s['nodes']} {s['time']:.1f}s"
    print(f"| {q} | {'働く' if k else ''} | {f(sa)} | {f(sb)} | {v} |")
