"""count256.jsonl をまとめる: python3 count256tab.py count256.jsonl。sign の 1 行 = [書き換え, 不等式, 裏返る, 混ざる, 変わった行, 非零の前, 後, 秒] (前処理の回ごと)、pre = [消せる行, 行の数, 秒]。"""
import collections, json, sys
R = [json.loads(l) for l in open(sys.argv[1])]; print("問題", len(R), collections.Counter(r["end"] for r in R))
A = {r["problem"]: dict(end=r["end"], s=[sum(x[i] for x in r["sign"]) for i in range(5)] if r["sign"] else [0] * 5, nz=[(x[5], x[6]) for x in r["sign"] if x[4]], pre=sum(x[0] for x in r["pre"]), m=r["pre"][0][1] if r["pre"] else 0, t=sum(x[2] for x in r["pre"]), first=r["pre"][0][0] if r["pre"] else 0, tot=r["secs"]) for r in R}
v = A.values(); print("数えが出た問題", sum(bool(r["pre"]) for r in R), "| 書き換えのある問題", sum(a["s"][0] > 0 for a in v), "書き換え", sum(a["s"][0] for a in v), "うち不等式", sum(a["s"][1] for a in v))
for n, i in (("裏返る (規則 f が止める)", 2), ("混ざる (規則 b が止める)", 3)): print(n, sum(a["s"][i] > 0 for a in v), "問", sum(a["s"][i] for a in v), "本")
print("先に消せるクリーク行", sum(a["pre"] > 0 for a in v), "問", sum(a["pre"] for a in v), "本 / うち書き換えもある問題", sum(a["pre"] > 0 and a["s"][0] > 0 for a in v), "| 秒の和 %.2f 最大 %.2f" % (sum(a["t"] for a in v), max(a["t"] for a in v)))
print("\n| 問題 | 書き換え | 不等式 | 裏返る | 混ざる | 非零 前→後 | 先に消せる行 / 行 | 秒 |\n|---|---:|---:|---:|---:|---|---:|---:|")
for p, a in sorted(A.items(), key=lambda x: (-x[1]["s"][2], -x[1]["s"][3], -x[1]["pre"])):
    if a["s"][2] or a["s"][3] or a["pre"]: print(f"| {p} | {' | '.join('%d' % x for x in a['s'][:4])} | {' '.join('%d→%d' % x for x in a['nz'][:2])} | {a['pre']:.0f} / {a['m']:.0f} | {a['t']:.2f} |")
