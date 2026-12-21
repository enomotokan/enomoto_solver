"""解く測定 (res_s*.jsonl) の集計: python analysis/clqtab_20261220/agg.py
- 同じ (問題, cfg, 種) の行が複数の分担にあれば (分け直しの重なり)、先に見つかった 1 行だけを使う。
- (問題, スレッド数) ごとに def と tab を比べる: 状態・時間・目的値・下界・ノード数・根の下界。両方 optimal で目的値が違えば「答えの食い違い」。
- まとめ: 集合 (clq・p58) × スレッド数ごとに、解けた数、両方解けた問題の時間の比 (shifted geomean、shift 10 秒)、
  どちらも解けない問題の終わりの差 (gap) の比べ、速くなった・遅くなった問題 (1.5 倍以上で 10 秒以上の差)。"""
import json
import math
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
rows = {}
for f in sorted(D.glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        k = (r["problem"], r["cfg"], r["seed"])
        rows.setdefault(k, r)

by = defaultdict(dict)
for (p, cfg, seed), r in rows.items():
    by[(p, r["threads"], r["set"])][r["arm"]] = r["result"]


def solved(res):
    return res.get("status") in ("optimal", "infeasible")


def gap(res):
    z, b = res.get("objective"), res.get("bound")
    if z is None or b is None:
        return float("inf")
    return abs(z - b) / max(abs(z), abs(b), 1e-9)


def tm(res, tl=600.0):
    return min(res.get("time") or tl, tl) if solved(res) else tl


print("| 集合 | T | 問題 | 解けた def → tab | 時間の比 tab/def (両方解けた、sgm) | 答えの食い違い | crash など |")
print("|---|---|---|---|---|---|---|")
lines = []
for st in ("clq", "p58"):
    for th in (1, 4):
        ks = [k for k in by if k[1] == th and k[2] == st and "def" in by[k] and "tab" in by[k]]
        sd = sum(solved(by[k]["def"]) for k in ks)
        stb = sum(solved(by[k]["tab"]) for k in ks)
        both = [k for k in ks if solved(by[k]["def"]) and solved(by[k]["tab"])]
        lr = [math.log((tm(by[k]["tab"]) + 10) / (tm(by[k]["def"]) + 10)) for k in both]
        ratio = math.exp(sum(lr) / len(lr)) if lr else float("nan")
        bad = [k[0] for k in both if by[k]["def"].get("status") == "optimal" and by[k]["tab"].get("status") == "optimal"
               and abs(by[k]["def"]["objective"] - by[k]["tab"]["objective"]) > 1e-6 * max(1.0, abs(by[k]["def"]["objective"]))]
        bad += [k[0] for k in both if by[k]["def"].get("status") != by[k]["tab"].get("status")]
        crash = [f"{k[0]}:{a}:{by[k][a].get('status')}" for k in ks for a in ("def", "tab") if by[k][a].get("status") not in ("optimal", "infeasible", "time_limit")]
        print(f"| {st} | {th} | {len(ks)} | {sd} → {stb} | {ratio:.3f} ({len(both)} 問) | {', '.join(bad) or 'なし'} | {', '.join(crash) or 'なし'} |")
        for k in sorted(ks):
            d, t = by[k]["def"], by[k]["tab"]
            td, tt = tm(d), tm(t)
            mark = ""
            if solved(d) != solved(t):
                mark = "解ける ↑" if solved(t) else "解けない ↓"
            elif solved(d) and abs(tt - td) >= 10 and max(tt, td) / max(min(tt, td), 1e-9) >= 1.5:
                mark = "速い" if tt < td else "遅い"
            elif not solved(d) and not solved(t):
                gd, gt = gap(d), gap(t)
                if gd != gt and max(gd, gt) > 0 and abs(gd - gt) / max(gd, gt) >= 0.1:
                    mark = "gap 小" if gt < gd else "gap 大"
            lines.append(f"| {k[0]} | {st} | {th} | {d.get('status')} {td:.1f} | {t.get('status')} {tt:.1f} | {d.get('objective')} / {t.get('objective')} | "
                         f"{d.get('bound')} / {t.get('bound')} | {d.get('nodes')} / {t.get('nodes')} | {d.get('root_bound')} / {t.get('root_bound')} | {mark} |")
print()
print("| 問題 | 集合 | T | def (状態 秒) | tab | 目的値 def / tab | 下界 def / tab | ノード def / tab | 根の下界 def / tab | 印 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for l in lines:
    print(l)
