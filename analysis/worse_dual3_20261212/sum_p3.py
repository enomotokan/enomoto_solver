"""plan3 (res_p3.jsonl など) のまとめ: 印 (種の番号を除いた名前) ごとに、同じ問題・スレッド・秒・種の組で def と比べる。
使い方: python3 analysis/worse_dual3_20261212/sum_p3.py [res ファイル] [比べる印...]"""
import json, math, sys, collections
f = sys.argv[1] if len(sys.argv) > 1 else "analysis/worse_dual3_20261212/res_p3.jsonl"
rows = {}
for line in open(f):
    r = json.loads(line)
    tag = r["tag"]
    base, _, seed = tag.partition("_s")
    rows[(r["problem"], r["threads"], r["tl"], base, seed)] = r["result"]
arms = sorted({k[3] for k in rows} - {"def"})
if len(sys.argv) > 2:
    arms = sys.argv[2:]
fmt = lambda v: "-" if v is None else f"{v:.6g}"
def t(res, tl):
    return res["time"] if res["status"] == "optimal" else tl
for arm in arms:
    for th in ("1", "4"):
        pairs = [(k, rows[k], rows[(k[0], k[1], k[2], "def", k[4])]) for k in rows if k[3] == arm and k[1] == th and (k[0], k[1], k[2], "def", k[4]) in rows]
        if not pairs:
            continue
        print(f"== {arm} {th}T ({len(pairs)} 組)")
        per = collections.defaultdict(list)
        for k, a, d in pairs:
            per[(k[0], k[2])].append((d, a))
        lr = []
        sa = sd = 0
        for (p, tl), v in sorted(per.items()):
            td = [t(d, tl) for d, _ in v]
            ta = [t(a, tl) for _, a in v]
            sd += sum(d["status"] == "optimal" for d, _ in v)
            sa += sum(a["status"] == "optimal" for _, a in v)
            for x, y in zip(td, ta):
                lr.append(math.log((y + 1) / (x + 1)))
            gap = lambda r: "" if r["status"] == "optimal" else f" b={fmt(r.get('bound'))}/o={r.get('objective')}"
            rd = " ".join(fmt(x.get("root_bound")) for x, _ in v[:1])
            ra = " ".join(fmt(y.get("root_bound")) for _, y in v[:1])
            print(f"  {p:28s} {tl:5.0f}s def {' '.join(f'{x:6.1f}' for x in td)}  {arm} {' '.join(f'{x:6.1f}' for x in ta)}  root {rd} -> {ra}{gap(v[0][1])}")
        print(f"  比 (幾何平均、+1 秒) {math.exp(sum(lr)/len(lr)):.3f}、解けた数 def {sd} -> {arm} {sa}")
