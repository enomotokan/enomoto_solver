"""ROWSYMH の木の診断 t の集計: python summ3.py [res3.jsonl [ログの場所]]
問題・スレッドごとに、種 1〜3 の合計で:
- ノードの数 (LP を見たもの)、破れたノードの数と割合。
- 重み (0.5^深さ) の和: 全体、破れたノード、そのうち分枝したもの (不等式で刈れたはずの重み)・下界で刈ったもの・ほか。
- 破れの最大と平均 (|cᵀx̂| と 1 の大きい方で割ったもの)、分離の秒 (ノードあたり)、試した τ。
- 深さ別の破れたノード / LP を見たノード (種を合わせる)。"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
f = sys.argv[1] if len(sys.argv) > 1 else str(D / "res3.jsonl")
rows = [json.loads(l) for l in open(f) if l.strip()]
print("行", len(rows), "版", sorted({r["commit"] for r in rows}), "crash", [r["name"] for r in rows if r["result"].get("status") not in ("optimal", "infeasible", "time_limit")])
PAT = re.compile(r"nodes (\d+) with LP (\d+) violated (\d+); weight total (\S+) with LP (\S+) violated (\S+) \(pruned by bound (\S+), branched (\S+), other (\S+)\); "
                 r"violated closed by bound (\d+) branched (\d+) other (\d+); violation max (\S+) mean (\S+); separation (\S+)s for (\d+) taus; by depth violated/with LP \[([^\]]*)\]")
agg = defaultdict(lambda: {"runs": 0, "n": [0, 0, 0], "w": [0.0] * 6, "how": [0, 0, 0], "max": 0.0, "vsum": 0.0, "secs": 0.0, "taus": 0, "depth": defaultdict(lambda: [0, 0]), "status": []})
LOGS = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "logs"
for r in rows:
    a = agg[(r["problem"], r["threads"])]
    a["runs"] += 1
    a["status"].append(f"{r['result'].get('status', '?')[:3]} {r['result'].get('time') or 0:.1f}")
    # 結果の行の keep は 400 字で切れる (深さ別の並びが落ちる) ので、ログがあればログの全文から読む
    lf = LOGS / f"{r['name']}.log"
    lines = [l for l in lf.read_text(errors="replace").splitlines() if "ROWSYMH tree" in l] if lf.exists() else r["keep"]
    for k in lines:
        m = PAT.search(k)
        if not m:
            continue
        g = m.groups()
        for i in range(3):
            a["n"][i] += int(g[i])
        for i in range(6):
            a["w"][i] += float(g[3 + i])
        for i in range(3):
            a["how"][i] += int(g[9 + i])
        a["max"] = max(a["max"], float(g[12]))
        a["vsum"] += float(g[13]) * int(g[2])
        a["secs"] += float(g[14])
        a["taus"] += int(g[15])
        for item in g[16].split():
            d, v = item.split(":")
            vv, ss = v.split("/")
            a["depth"][d.rstrip("+")][0] += int(vv)
            a["depth"][d.rstrip("+")][1] += int(ss)
for th in (1, 4):
    print(f"\n=== {th}T (種 1〜3 の合計)")
    print("問題 | LP を見たノード | 破れたノード (割合) | 重み: 全体 / 破れ (分枝・下界・ほか) | 破れの最大・平均 | 分離の秒/ノード | 結果")
    tot = [0, 0, 0.0, 0.0, 0.0]
    for (p, t), a in sorted(agg.items()):
        if t != th:
            continue
        n, w = a["n"], a["w"]
        frac = n[2] / n[1] if n[1] else 0.0
        wf = w[2] / w[0] if w[0] else 0.0
        per = a["secs"] / n[1] if n[1] else 0.0
        tot[0] += n[1]
        tot[1] += n[2]
        tot[2] += w[0]
        tot[3] += w[2]
        tot[4] += w[4]
        print(f"{p} | {n[1]} | {n[2]} ({100 * frac:.2f}%) | {w[0]:.3g} / {w[2]:.3g} = {100 * wf:.3g}% (分枝 {w[4]:.3g}・下界 {w[3]:.3g}・ほか {w[5]:.3g}) | "
              f"{a['max']:.2e}・{(a['vsum'] / n[2]) if n[2] else 0:.2e} | {per * 1e3:.3f} ms ({a['taus']} τ) | {', '.join(a['status'])}")
    print(f"合計: LP を見たノード {tot[0]}、破れたノード {tot[1]} ({100 * tot[1] / max(1, tot[0]):.2f}%)、重み 全体 {tot[2]:.3g}・破れ {tot[3]:.3g}・破れて分枝 {tot[4]:.3g}")
    dep = defaultdict(lambda: [0, 0])
    for (p, t), a in agg.items():
        if t == th:
            for d, (v, s) in a["depth"].items():
                dep[int(d)][0] += v
                dep[int(d)][1] += s
    print("深さ別 (破れ/LP): " + " ".join(f"{d}:{v}/{s}" for d, (v, s) in sorted(dep.items())))
