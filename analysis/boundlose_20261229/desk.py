"""机上: python3 desk.py → desk.md。既定の走の「木の平均の伸び (g / 秒)」と、c30 の走の「根の直近の伸び (g / 秒)」を並べ、根の伸びが木の平均を下回る時刻を出す。
木の平均 = (根の終わりの g − 終わりの g) ÷ (600 − 根が終わった秒)。根の直近 = 直近の手間が、ループ開始からの手間の 1/4 にあたる窓での g の下がり ÷ 秒。時計は壁の秒 (ログの行)。"""
import json
from pathlib import Path
import split as S
from arms_lib import root_ours
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res5.jsonl"): r = json.loads(l); R[r["p"], r["q"], r["arm"]] = r
o = ["| 問題 | スレッド | 並び | 既定: 根の終わり (秒, g) → 終わりの g | 木の平均 (g/秒) | 根のカットの伸びが木の平均を下回る秒 (その g) | c30 の根の終わり (秒, g) → 終わりの g |", "|---|---|---|---|---|---|---|"]
for t in ("1t600", "4t600"):
    for p in dict.fromkeys(k[0] for k in R):
        for q in (0, 1):
            d, c = R.get((p, q, "def_" + t)), R.get((p, q, "c30_" + t))
            if not d or not c: continue
            a, b = root_ours(p, q, "def_" + t), root_ours(p, q, "c30_" + t); gd, gc = S.g(p, d["bound"]), S.g(p, c["bound"])
            v = (a[-1][1] - gd) / max(600 - a[-1][0], 1); t0 = b[0][0]; x = None
            for i, (s, g, _) in enumerate(b):
                if s < a[-1][0]: continue
                w = s - max((s - t0) / 4, 1e-9); j = max((k for k in range(i + 1) if b[k][0] <= w), default=0)
                if (b[j][1] - g) / max(s - b[j][0], 1e-9) <= v: x = (s, g); break
            o.append(f"| {p} | {t} | {q} | {a[-1][0]:.0f}, {a[-1][1]:.3g} → {gd:.3g} | {v:.2g} | {'%.0f (%.3g)' % x if x else '最後まで上'} | {b[-1][0]:.0f}, {b[-1][1]:.3g} → {gc:.3g} |")
(D / "desk.md").write_text("\n".join(o) + "\n"); print("\n".join(o))
