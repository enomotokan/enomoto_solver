"""LCGFORM の集計: python3 analysis/lcgform_20261229/summ.py res.jsonl [スレッド] [腕,…] → 種類ごとの表と、見込みありの組。README の 3 節の線で判定する。"""
import json, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parent
f = sys.argv[1]; th = int(sys.argv[2]) if len(sys.argv) > 2 else 4; arms = sys.argv[3].split(",") if len(sys.argv) > 3 else ["cuts"]
KEYS = ("rows", "terms", "conts", "ever", "checks", "check_terms", "bad_sol", "secs", "dup", "st_cont")
ORDER = ["clique", "implbd", "balcut", "mtz", "psplit", "flowsplit", "cover", "flowcover", "cmir1", "zerohalf", "path", "mcf", "tableau", "other"]
tab = collections.defaultdict(dict); tot = {}
for l in open(D / f):
    r = json.loads(l)
    p, t, _, sd, arm = r["key"]
    if t != th or arm not in arms:
        continue
    k0 = (p, arm)
    o = tot[k0] = {"cl": [0] * 3, "ow": 0, "og": 0, "conf": 0, "fix": 0, "run": 0.0}
    for c in r["cutrow"]:
        o["cl"] = [a + b for a, b in zip(o["cl"], c["cl"])]; o["ow"] += c["others"][0]; o["og"] += c["others"][1]
        o["conf"] += c["conf"]; o["fix"] += c["fix"]; o["run"] += c["run_secs"]
    for q in r["leafrow"]:
        if q["kind"] in ("leaf", "tree"):
            continue
        a = tab[q["kind"]].setdefault(k0, collections.Counter())
        for k in KEYS:
            a[k] += q[k]
        a["sc"] += sum(map(sum, q["sc"])); a["st"] += sum(map(sum, q["st"])); a["dc"] += q["dead"][1]; a["dl"] += q["dead"][2]
        for i, v in enumerate(q["pair"]): a[f"p{i}"] += v
        for i, v in enumerate(q["sh"]): a[f"s{i}"] += v
        for n in ("sc_dep", "st_dep"):
            for i, v in enumerate(q[n]): a[f"{n}{i}"] += v
detail = []
print("| 種類 | 行のある問題 | 数えた組 | 行 / 平均の長さ | 新しい矛盾 | 新しい締め (決定 0〜1 個で) | 1 本あたり 矛盾 / 締め | 一度でも出した行 | 手間あたり (今の知識との比) | 節の長さ 影 / 実際 (組) | 線 B | 線 W | 見込みあり |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for kd in ORDER:
    if kd not in tab: continue
    s = collections.Counter(); nb = nw = 0; good = []; m = 0; og = ow = 0; ow1 = 0.0
    for k0, a in tab[kd].items():
        s.update(a); o = tot[k0]
        if a["rows"] < 5: continue
        m += 1
        eff = (a["sc"] + a["st"] + 1) / (a["check_terms"] + 1); oth = (o["og"] + 1) / (o["ow"] + 1)
        B = a["dc"] - a["sc"] >= 0.05 * max(o["conf"], 1); W = eff >= oth
        L = None if a["p0"] < 10 else a["p1"] <= a["p3"]
        nb += B; nw += W; ow1 += oth * a["check_terms"]
        if B and W and L is not False: good.append(k0[0])
        detail.append((kd, k0[0], a, o, eff / oth, B, W, L))
    r = max(s["rows"], 1)
    pr = f"{s['p1']/s['p0']:.0f} / {s['p3']/s['p0']:.0f} ({s['p0']})" if s["p0"] else "—"
    print(f"| {kd} | {len(tab[kd])} | {m} | {s['rows']} / {s['terms']/r:.1f} | {s['sc']} | {s['st']} ({s['st_dep0']+s['st_dep1']}) | {s['sc']/r:.4f} / {s['st']/r:.3f} | {100*s['ever']/r:.1f}% | {(s['sc']+s['st'])/max(ow1,1e-9):.2f} | {pr} | {nb} | {nw} | {len(good)}/{m} {' '.join(good)} |")
if "-v" in sys.argv:
    print("\n| 種類 | 問題 | 行 | 矛盾 | 締め | 今の衝突 | 避けられる衝突 | 手間あたりの比 | 節 影/実際 (組) | 線 |\n|---|---|---|---|---|---|---|---|---|---|")
    for kd, p, a, o, e, B, W, L in detail:
        if a["sc"] + a["st"]:
            pr = f"{a['p1']/a['p0']:.0f}/{a['p3']/a['p0']:.0f} ({a['p0']})" if a["p0"] else "—"
            print(f"| {kd} | {p} | {a['rows']} | {a['sc']} | {a['st']} | {o['conf']} | {100*(a['dc']-a['sc'])/max(o['conf'],1):.1f}% | {e:.2f} | {pr} | {'B' if B else ''}{'W' if W else ''}{'' if L is None else 'L' if L else '(長)'} |")
