"""LCGHARM の集計: python analysis/lcgharm_20261210/summ.py
問題 × スレッド × 腕ごとに、種 1〜3 の時間の幾何平均 (時間切れは 60 秒)・解けた数・CPU 秒 / 壁時計秒・LCG の秒・役の入れ替え・成果・木で LCG の節が使われた数を並べる。"""
import json, math, re
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in (D / "res.jsonl").read_text().splitlines() if l.strip()]
g = defaultdict(list)
for r in R: g[(r["problem"], r["threads"], r["arm"])].append(r)
# 答えの食い違い
opt = defaultdict(set)
for r in R:
    if r["result"].get("status") == "optimal": opt[r["problem"]].add(round(r["result"]["objective"], 4))
bad = {p: v for p, v in opt.items() if max(v) - min(v) > 1e-6 * max(1, abs(max(v)))}
print("食い違い:", bad or "なし")

def last(lines, pre):
    v = [l for l in lines if l.startswith(pre)]
    return v[-1] if v else None

def info(r):
    res = r["result"]; L = res.get("lines", [])
    t = res.get("time") if res.get("status") == "optimal" else r["tl"]
    o = {"t": t, "ok": res.get("status") == "optimal", "cpu": (res["cpu_user"] + res["cpu_sys"]) / max(r["wall"], 1e-9)}
    lt = [json.loads(l[len("LCGTHREAD: "):]) for l in L if l.startswith("LCGTHREAD: {")]
    if lt:
        o["lcg_s"] = sum(x["lcg_secs"] for x in lt); o["learned"] = sum(x["learned"] for x in lt)
        o["p_lcg"] = sum(x["p_lcg"] for x in lt); o["closed"] = any(x["closed_at"] is not None for x in lt)
        o["flips"] = sum(x["to_tree"] + x["to_lcg"] for x in lt); o["sols"] = sum(x["tree_sols"] for x in lt)
    fl = [json.loads(l[len("LCGHARM flips: "):]) for l in L if l.startswith("LCGHARM flips: ")]
    if fl:
        f0 = [e[0] for x in fl for e in x["log"] if e[1] == 0]
        o["first_park"] = f0[0] if f0 else None
    tr = [l for l in L if l.startswith("MIP: LCGHARM tree:")]
    if tr:
        n = [list(map(int, re.findall(r"\d+", l))) for l in tr]
        o["tree_add"] = sum(x[0] for x in n); o["tree_conf"] = sum(x[1] for x in n); o["tree_tight"] = sum(x[2] for x in n)
    bk = [l for l in L if l.startswith("MIP: LCGBANK:")]
    if bk:
        m = re.search(r"LCG ([\d.]+)s of ([\d.]+)s", bk[-1])
        if m: o["bank_lcg"] = float(m.group(1)); o["bank_el"] = float(m.group(2))
    o["n_lcg_calls"] = res.get("n_lcg_calls", 0)
    return o

gm = lambda v: math.exp(sum(math.log(max(x, 0.1)) for x in v) / len(v))
mean = lambda v: sum(v) / len(v) if v else float("nan")
for th in (1, 4):
    print(f"\n## {th}T")
    print("問題 | 腕 | 解けた | 時間 gm | 既定比 | CPU/壁 | LCG 秒 | 学んだ節 | 木で LCG 節 (入れた/矛盾/締め) | 入れ替え | 最初に木へ | p_lcg | 閉じた")
    for p in sorted({k[0] for k in g}):
        base = gm([info(r)["t"] for r in g[(p, th, "def")]])
        for arm in ("def", "nolcg", "nolin", "nothr"):
            I = [info(r) for r in sorted(g[(p, th, arm)], key=lambda r: r["seed"])]
            if not I: continue
            tm = gm([i["t"] for i in I])
            lcg = [i.get("lcg_s", i.get("bank_lcg", 0)) for i in I]
            f = lambda k, fmt="{:.0f}": "/".join(fmt.format(i[k]) if i.get(k) is not None else "-" for i in I)
            print(f"{p} | {arm} | {sum(i['ok'] for i in I)}/3 | {tm:.1f} | {tm/base:.2f} | {mean([i['cpu'] for i in I]):.2f} | {'/'.join(f'{x:.1f}' for x in lcg)} | {f('learned')} | "
                  f"{f('tree_add')}/{f('tree_conf')}/{f('tree_tight')} | {f('flips')} | {f('first_park','{:.1f}')} | {f('p_lcg','{:.2g}')} | {f('closed','{}')}")
