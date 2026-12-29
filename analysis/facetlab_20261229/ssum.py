"""scan.py の出力のまとめ: python3 ssum.py 出力.jsonl → 問題 × 段の、測れた塊・外の塊・外の割合・距離の中央/最大"""
import sys, json, collections, statistics as st
R = [json.loads(l) for l in open(sys.argv[1])]; P = {r["p"]: r for r in R if "kinds" in r}; D = collections.defaultdict(list)
for r in R:
    if "st" in r: D[r["p"], r["st"]].append(r)
print("問題 分数 行の種類 | 段: 測れた/外/打切/飛ばし 距離の中央・最大")
for p, q in P.items():
    s = f'{p} {q["frac"]} ' + ",".join(f"{k}{v}" for k, v in q["kinds"].items() if v)
    for t in ("r1", "r1a", "r2a", "r3a", "r4a"):
        L = D[p, t]; o = [r["d"] for r in L if r["r"] == "out"]; n = sum(r["r"] in ("in", "out") for r in L)
        s += f' | {t}: {n}/{len(o)}/{sum(r["r"] == "lim" for r in L)}/{sum(r["r"] in ("skip", "err", "inf") for r in L)}' + (f" {st.median(o):.3g}・{max(o):.3g}" if o else "")
    print(s)
for r in R:
    if "err" in r: print(r)
c = collections.Counter(r.get("e") for r in R if r.get("r") == "err"); print(c.most_common(5))
