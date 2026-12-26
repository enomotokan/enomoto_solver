"""0.42 C で見送りが再スタートに変わる問題の、見込みの得 (w·s − 0.42 C) を並べる。python3 flips_gain.py (flips.json から)"""
import json
print("| 問題 | 求解 (秒) | w | s | C | w·s − 0.42 C (秒) | 求解との比 |\n|---|---|---|---|---|---|---|"); tot = 0
for r in sorted(json.load(open("flips.json")), key=lambda r: r["problem"]):
    if r["dir"] != "fixwide": continue
    h = [s for s in r["seg"] if not s[4] and s[0] * s[1] >= .42 * s[2]]
    if h: w, s, c, k, _ = h[0]; g = w * s - .42 * c; tot += g; print(f"| {r['problem']} | {r['T']:.1f} | {w} | {s} | {c} ({'測' if k == 'measured' else '見'}) | {g:.1f} | {g / r['T']:.1%} |")
print("計", round(tot, 1))
