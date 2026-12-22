"""偏りの表: PLUNGEDEEP の行の「始めの深さ別」から、腕ごと・深さの帯ごとに (回数, 生の重み / 手間, 割合 / 手間) を並べる。
使い方: python3 analysis/plunge_20261222/bias.py 結果.jsonl [腕]"""
import json, re, sys
arm = sys.argv[2] if len(sys.argv) > 2 else None
for l in open(sys.argv[1]):
    r = json.loads(l)
    if arm and r["arm"] != arm:
        continue
    pd = r.get("pd") or {}
    bd = pd.get("by_depth", "")
    rows = re.findall(r"\[(\d+)\+: sib (\S+) (\S+) (\S+) \| q (\S+) (\S+) (\S+)\]", bd)
    print(f"## {r['problem']} ({r['arm']}, 種 {r['seed']}): 回数 {pd.get('dives')}, {pd.get('arms', '')}")
    print("| 始めの深さ | 兄弟 回数 | 兄弟 生/手間 | 兄弟 割合/手間 | 待ち行列 回数 | 待ち行列 生/手間 | 待ち行列 割合/手間 |")
    print("|---|---|---|---|---|---|---|")
    for d, sn, sr, sf, qn, qr, qf in rows:
        print(f"| {d}+ | {float(sn):.0f} | {sr} | {sf} | {float(qn):.0f} | {qr} | {qf} |")
    print()
