"""候補作り + 罰金の秒が全体に占める割合と良し悪し: python share.py 結果 腕の列。秒は行・式を作って罰金を出すまで (式の強分枝・足した行の解き直しは含まない)"""
import json, re, sys
L = [json.loads(l) for l in open(sys.argv[1])]; B = {(r["p"], r["seed"]): r for r in L if r["arm"] == "base"}
for a in sys.argv[2].split(","):
    print(f"== {a}: 問題 組 | 既定 秒・節 → 腕 秒・節 | 候補作り + 罰金 秒 (割合) | 行・式で分けた節の割合 | 下界 既定 → 腕")
    for r in L:
        b = B.get((r["p"], r["seed"])); m = re.search(r"nodes (\d+).*?branched_on_rows (\d+).*?penalty_secs (\S+)", r["brrow"] or "")
        if r["arm"] != a or not b or not m: continue
        t = r["time"] or 0; print(f"{r['p']:22}{r['seed']:>3} | {b['time']:.1f}・{b['nodes']} → {t:.1f}・{r['nodes']} | {float(m[3]):.1f} ({float(m[3]) / max(t, 1e-9):.2f}) | {int(m[2]) / max(int(m[1]), 1):.2f} | {b['bound']:.8g} → {r['bound']:.8g}")
