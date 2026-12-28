"""CORECUT の段 1 の表: python tab.py 結果.jsonl  — 区切り k ごとに 核だけ・LP だけ・流れ A の LP + 核・流れ B (往復) の下界、行の数え"""
import json, sys
for r in map(json.loads, open(sys.argv[1])):
    R = r["recs"]; root = next((x for x in R if x.get("at") == "root"), None)
    print(f"\n## {r['problem']}" + (" (時間切れ)" if r["timeout"] else ""))
    if not root:
        print("  根まで届かない・根で閉じた", R[:1]); continue
    z0, ub = root["z_lp"], root["ub"]
    print(f"  LP だけ {z0:.6g}  上限 {ub:.6g}  根の秒 {root['secs']}  対称性 {root['sym']}")
    best = {"core": -1e300, "A": -1e300, "B": -1e300}
    for x in R:
        if x["at"] in "AB" and "core" in x:
            if x["at"] == "A":
                best["core"] = max(best["core"], x["core"])
            v = x["z"] if x["lp_ok"] else -1e300
            best[x["at"]] = max(best[x["at"]], v, x["core"] if x["at"] == "B" else -1e300)
            print(f"  {x['at']}{x['k']} 役 {x['core']:.6g} LP+行 {v:.6g} | 核 {x['cores']} 行 {x['cuts']} (弱めず {x['exact']}, 打切頼り {x['dep']}, 捨 {x['lost']}, 長さ {x['len']}) 破る {x['viol']} 効き {x['eff']} 足す {x['added']} | 役 {x['core_secs']}s LP {x['lp_secs']}s{' 終' if x['done'] else ''}")
        elif x.get("none"):
            print(f"  {x['at']}{x['k']} 核の役を作れない")
    g = max(ub - z0, 0) if ub < 1e299 else abs(z0); ref = max(z0, best["core"])
    for f in "AB":
        d = best[f] - ref
        print(f"  流れ {f}: 最良 {best[f]:.6g} 対 良い方 {ref:.6g} → {'越えた' if d > 1e-3 * g and best[f] > -1e299 else '越えない'} ({100 * d / g if g else 0:+.2f}% 隙間比)" if best[f] > -1e299 else f"  流れ {f}: なし")
