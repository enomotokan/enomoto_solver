"""cvs 3 問 × 種 1〜3 と neos-826650 (種 1) の腕 (def・ba・bab・bap) を並べる: python analysis/slow_coll_20261219/orbsplit/stats_cvs.py
ログ (logs_cvs/<問題>_<腕>_s<種>.log、cvs の種 1 の def・ba は logs300/<問題>_<腕>.log) から、終わりの界・暫定解・ノード・開いたノード・
葉 (界で刈る / 実行不能)・潜りの底の平均の深さ・オービトープの固定と刈りを拾う。"""
import json, re
from pathlib import Path
D = Path(__file__).resolve().parent
def log(p, arm, sd):
    f = D / f"logs_cvs/{p}_{arm}_s{sd}.log"
    if not f.exists() and sd == 1:
        f = D / f"logs300/{p}_{arm}.log"
    return f.read_text(errors="replace") if f.exists() else None
res = {}
for l in open(D / "res_cvs.jsonl"):
    r = json.loads(l); res[(r["problem"], r["arm"], r["seed"])] = r["res"]
for l in open(D / "res300.jsonl"):
    r = json.loads(l); res.setdefault((r["problem"], r["arm"], 1), r["res"])
def last(pat, s, cast=float):
    m = re.findall(pat, s)
    return cast(m[-1]) if m else None
print("| 問題 | 種 | 腕 | 暫定解 / 界 | ノード | 開いたまま | 葉: 界 / 実行不能 | 潜りの深さ | オービトープの固定 / 刈り | 分枝の前の試し: 試し / 片側 / 両側 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for p, seeds in [("cvs08r139-94", [1, 2, 3]), ("cvs16r89-60", [1, 2, 3]), ("cvs16r106-72", [1, 2, 3]), ("neos-826650", [1])]:
    for sd in seeds:
        for arm in ["def", "ba", "bab", "bap"]:
            s = log(p, arm, sd); x = res.get((p, arm, sd))
            if s is None or x is None:
                continue
            op = last(r"nodes +\d+ open +(\d+)", s, int)
            lb, li = (last(r"NODEROWS_ADAPT\): leaves infeasible (\d+) bound (\d+)", s, lambda t: t) or (None, None))
            dep = last(r"mean depth of dive bottoms ([0-9.]+)", s)
            orb = re.findall(r"orbitopes \d+: fixed (\d+) bounds, pruned (\d+) nodes", s)
            orb = f"{orb[-1][0]} / {orb[-1][1]}" if orb else "-"
            pb = re.findall(r"ORBITOPE_PREBRANCH: tried (\d+), fixed one side (\d+), both sides infeasible (\d+)", s)
            pb = " / ".join(pb[-1]) if pb else "-"
            print(f"| {p} | {sd} | {arm} | {x.get('objective')} / {round(x.get('bound') or 0, 2)} | {x.get('nodes')} | {op} | {li} / {lb} | {dep} | {orb} | {pb} |")
