"""res_tree.jsonl の集計: ノード数と LP の反復の、base に対する比 (種ごとの比の幾何平均)。
両方の腕が解けた種だけで比を出し、片方だけが時間切れなら「以上/以下」の向きが分かるように数を出す。
葉・PRLP の手間を足した反復の比も出す (葉: DLEND の反復、PRLP・確かめ: res_vpc.jsonl)"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent; L = lambda f: [json.loads(l) for l in open(D / f)]  # noqa: E731
R = {(r["prefix"], r["arm"], r["seed"]): r for r in L("res_tree.jsonl")}; V = {r["prefix"]: r for r in L("res_vpc.jsonl")}; LE = {}
for r in L("res.jsonl"):
    for k in (4, 16, 64):
        h = next((x for x in r["leaf"] if x["mode"] == "own" and x["live"] >= k and x["restarts"] == r["root"][-1]["restarts"]), None)
        if h: LE[f"{r['problem']}@{k}"] = h["iters"]
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")  # noqa: E731
all_ = {}
print("| 問題@葉 | 腕 | 解けた種 (base/腕) | ノード (base → 腕、種 1・2・3) | ノードの比 | 反復の比 | 葉とカットの手間を足した反復の比 | 終わりの下界 (種の平均 base → 腕) |\n|---|---|---|---|---|---|---|---|")
for p in sorted({k[0] for k in R}):
    b = [R.get((p.split("@")[0] + "@16", "base", s)) for s in (1, 2, 3)]
    for arm in ("cut", "cut1", "obj"):
        a = [R.get((p, arm, s)) for s in (1, 2, 3)]
        if None in a or None in b: continue
        ex = LE.get(p, 0) + V[p]["it_prlp"] + V[p]["it_chk"] + V[p]["it_leaf"]; ok = lambda r: r["status"] == "optimal"  # noqa: E731
        P = [(x, y) for x, y in zip(b, a) if ok(x) and ok(y)]; n = gm([(y["nodes"] + 1) / (x["nodes"] + 1) for x, y in P]); i = gm([y["iters"] / x["iters"] for x, y in P]); t = gm([(y["iters"] + (ex if arm != "obj" else 0)) / x["iters"] for x, y in P])
        bd = lambda v: sum(x["bound"] or 0 for x in v) / 3  # noqa: E731
        print(f"| {p} | {arm} | {sum(map(ok, b))}/{sum(map(ok, a))} | {'・'.join(str(x['nodes']) for x in b)} → {'・'.join(str(x['nodes']) for x in a)} | {n:.2f} | {i:.2f} | {t:.2f} | {bd(b):.2f} → {bd(a):.2f} |")
        if P: all_.setdefault((p.split("@")[1], arm), []).append((n, i, t))
for k, v in sorted(all_.items()): print(k, "問題", len(v), "幾何平均 ノード %.2f 反復 %.2f 手間込み %.2f" % tuple(gm([x[j] for x in v]) for j in range(3)))
