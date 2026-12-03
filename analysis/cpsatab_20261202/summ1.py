"""1 節の集計: python summ1.py [res1.jsonl] → 部品ごとの改善の回数・改善量の取り分・最初の解・最後の解 (ワーカー数ごと)。
- 改善量の取り分: 1 回の (問題, ワーカー, 種) で、最初の解から最後の解までの目的値の改善を 1 とし、各改善 (前の値 − 新しい値) の割合を部品に足す。
  問題ごとに回の数で割って平均し (問題の重みを揃える)、問題について足す。
- 部品の組: 名前から `_lns` を除いた近傍名、`ls*`・`fj*` は局所探索、`default_lp` などの問題全体の作業者はそのまま。"""
import json, sys, collections
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res1.jsonl")]
def grp(n):
    if n.startswith("ls") or n.startswith("fj") or "violation" in n: return "LS:" + n.split("(")[0]
    if n.endswith("_lns"): return "LNS:" + n[:-4]
    return "full:" + n
for w in sorted({r["workers"] for r in rows}, reverse=True):
    R = [r for r in rows if r["workers"] == w]
    probs = sorted({r["problem"] for r in R})
    cnt = collections.Counter(); share = collections.defaultdict(float); first = collections.Counter(); last = collections.Counter()
    perprob = {}
    for p in probs:
        rp = [r for r in R if r["problem"] == p]
        sh = collections.defaultdict(float)
        for r in rp:
            inc = r["inc"]
            if not inc: continue
            # 最大化の問題は値が増える: 改善の向きを最初と最後で決める
            tot = abs(inc[0][1] - inc[-1][1])
            first[grp(inc[0][2])] += 1 / len(rp); last[grp(inc[-1][2])] += 1 / len(rp)
            for i, (t, z, n) in enumerate(inc):
                cnt[grp(n)] += 1
                if i and tot > 0:
                    sh[grp(n)] += abs(inc[i - 1][1] - z) / tot / len(rp)
        for k, v in sh.items(): share[k] += v
        perprob[p] = sorted(sh.items(), key=lambda kv: -kv[1])[:3]
    print(f"== {w} ワーカー ({len(R)} 回、{len(probs)} 問)")
    print("| 部品 | 改善の回数 | 改善量の取り分 (問題の和) | 最初の解 (問題の和) | 最後の解 (問題の和) |")
    print("|---|---:|---:|---:|---:|")
    keys = sorted(set(cnt) | set(first), key=lambda k: -(share[k] + first[k] + last[k]))
    for k in keys:
        print(f"| {k} | {cnt[k]} | {share[k]:.2f} | {first[k]:.2f} | {last[k]:.2f} |")
    print()
    print("問題ごとの改善量の取り分の上位 3:")
    for p, v in perprob.items():
        print(f"- {p}: " + ", ".join(f"{k} {x:.2f}" for k, x in v))
    print()
