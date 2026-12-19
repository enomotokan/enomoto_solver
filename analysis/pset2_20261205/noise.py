"""見張りの集合を選ぶための、P の 58 問の種どうしの揺れ: python analysis/pset2_20261205/noise.py → noise.json と標準出力
同じ版・同じ設定で種だけ違う回の組を、次の 4 つの計測から取る (1T と 4T は分ける)。
- analysis/candp2_20261203 の def_t1・def_t4 (種 1〜3)
- analysis/speedup_20261204/p_t*_s*.jsonl の fix・off (種 1〜3)
- analysis/lsboost_20261202/pdg の def_t1・def_t4 (種 1・2)
- analysis/lcg_20261202/lcgbankP の def_t1・def_t4 (種 1・2)
指標 (問題ごと、スレッドごと):
- sd: 種どうしの log(t + 1) の標準偏差。t は秒で、解けない回は 60。ずらし 1 秒は 0.1 秒未満で解ける問題の対数の揺れを抑えるため。
  組ごとの分散を自由度で重みづけて合わせ、その平方根を取る。
- tmax: 全部の回 (上の 4 つ) の最大の秒 (解けない回は 60 を越える印として 999)。境目に近いかは tmax > 40 で見る。
- 解けた率、ノード数の中央値 (根で解けるか)、型 (analysis/cpsat_20261202/kinds.json の 0-1・整数・混合)。
揺れの大きい問題 (noisy.json、summ.py が別に出す):
- (a) 1T か 4T の sd が log 1.25 (≒ 0.223) を超える (1 回の種の揺れだけで、害と見る 1.25 倍を越えうる)。
- (b) 60 秒の境目に近い: 1T か 4T で解けた率が 0 と 1 の間、または全部解けて最大の秒が 40 秒を超える。
見張りの集合 (guard.json): 1T・4T とも全回解け、最大の秒が 40 秒以下で、(a) に当たらない問題。そこから 0.2 秒以下で終わる問題
(4T の最大の秒 ≤ 0.2。ずらし 10 秒では差が見えず、型の偏りにも効かない) を外す。"""
import collections, glob, json, math, statistics, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
sys.path.insert(0, str(A / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
TL = 60.0
WALL = collections.defaultdict(list)  # (問題, スレッド) → 実時間 (plan.py の見積り)
G = collections.defaultdict(list)  # (源, 設定, スレッド, 問題) → [(種, t, 解けた, ノード)]
def add(src, r, cfg, th):
    res = r["result"]; ok = res.get("status") in ("optimal", "infeasible") and (res.get("time") or 1e9) <= TL
    G[(src, cfg, th, r["problem"])].append((r["seed"], res["time"] if ok else TL, ok, res.get("nodes")))
    if r.get("wall"): WALL[(r["problem"], th)].append(r["wall"])
for f in glob.glob(str(A / "candp2_20261203" / "res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] in ("def_t1", "def_t4"): add("candp2", r, "def", r["cfg"][-2:])
for f in glob.glob(str(A / "speedup_20261204" / "p_t*_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] in ("fix", "off"): add("speedup", r, r["cfg"], f"t{r['threads']}")
for src, pat in (("pdg", "lsboost_20261202/pdg/res_s*.jsonl"), ("lcgbankP", "lcg_20261202/lcgbankP/res_s*.jsonl")):
    for f in glob.glob(str(A / pat)):
        for l in open(f):
            r = json.loads(l)
            if r["cfg"] in ("def_t1", "def_t4"): add(src, r, "def", r["cfg"][-2:])
K = json.loads((A / "cpsat_20261202" / "kinds.json").read_text())
KIND = {"bin": "0-1", "binary": "0-1", "int": "整数", "integer": "整数", "mixed": "混合"}
out = {}
for p in PROBS:
    e = {"kind": KIND.get(K[p]["kind"], K[p]["kind"])}
    for th in ("t1", "t4"):
        ss = df = 0.0; ts = []; oks = []; nodes = []; groups = 0
        for (src, cfg, t_, q), v in G.items():
            if q != p or t_ != th: continue
            v = {s: (t, ok, n) for s, t, ok, n in v}  # 同じ種が 2 行あれば後の行
            xs = [math.log(t + 1) for t, _, _ in v.values()]
            ts += [t if ok else 999 for t, ok, _ in v.values()]; oks += [ok for _, ok, _ in v.values()]
            nodes += [n for _, _, n in v.values() if isinstance(n, (int, float))]
            if len(xs) >= 2:
                m = sum(xs) / len(xs); ss += sum((x - m) ** 2 for x in xs); df += len(xs) - 1; groups += 1
        e[th] = {"sd": round(math.sqrt(ss / df), 4) if df else None, "groups": groups, "runs": len(ts), "tmax": round(max(ts), 1) if ts else None,
                 "solved": round(sum(oks) / len(oks), 3) if oks else None, "nodes_med": statistics.median(nodes) if nodes else None,
                 "mean_wall": round(statistics.mean(WALL[(p, th)]), 1) if WALL[(p, th)] else None}
    out[p] = e
LIM = math.log(1.25)
noisy = {}
for p, e in out.items():
    why = []
    for th in ("t1", "t4"):
        x = e[th]
        if x["sd"] is not None and x["sd"] > LIM: why.append(f"sd {th[1]}T {x['sd']:.3f}")
        if x["solved"] is not None and 0 < x["solved"] < 1: why.append(f"解けた率 {th[1]}T {x['solved']:.2f}")
        elif x["solved"] == 1 and x["tmax"] > 40: why.append(f"最大 {th[1]}T {x['tmax']:.1f} 秒")
    if why: noisy[p] = why
guard = [p for p, e in out.items() if all(e[th]["solved"] == 1 and e[th]["tmax"] <= 40 and (e[th]["sd"] or 0) <= LIM for th in ("t1", "t4"))
         and e["t4"]["tmax"] > 0.2]
(D / "noisy.json").write_text(json.dumps({"note": "揺れの大きい問題 (noise.py の (a)・(b))。値は理由", "problems": noisy}, ensure_ascii=False, indent=1))
(D / "guard.json").write_text(json.dumps({"note": "見張りの集合 (60 秒、種は既定で 1〜3)。noise.py の規則で選んだ (README 2 節)。値は noise.json と同じ",
                                          "problems": [dict(problem=p, **out[p]) for p in guard]}, ensure_ascii=False, indent=1))
print(f"揺れの大きい問題 {len(noisy)}、見張り {len(guard)}: {' '.join(guard)}")
(D / "noise.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
rows = sorted(out.items(), key=lambda kv: -max(kv[1]["t1"]["sd"] or 0, kv[1]["t4"]["sd"] or 0))
print("| 問題 | 型 | sd 1T | sd 4T | 最大秒 1T | 最大秒 4T | 解けた率 1T / 4T | ノード中央値 1T / 4T | 回 1T / 4T |")
print("|---|---|---:|---:|---:|---:|---|---|---|")
for p, e in rows:
    a, b = e["t1"], e["t4"]
    print(f"| {p} | {e['kind']} | {a['sd']} | {b['sd']} | {a['tmax']} | {b['tmax']} | {a['solved']} / {b['solved']} | {a['nodes_med']} / {b['nodes_med']} | {a['runs']} / {b['runs']} |")
