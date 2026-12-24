"""対照: 「両方を試して良い方を続ける」決め方を、既定の種 a と既定の種 b (変数上下限は何も変えない) に当てる。ここで出る得は揺れの良い方を取った分。
続けて、M の束 (slow2_20261117、VB_IMPL だけ・木の時間) の問題ごとの比と、決め方がその問題で続けるかを照らす。python3 null.py"""
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): from multi import *
import glob, math
F2 = {p: v for p, v in F.items() if p not in ("neos-595904", "neos-1456979")}
def pairs(X, null):
    for v in X:
        for a, b in (((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2)) if null else ((1, 1), (2, 2), (3, 3))):
            yield dict(v[a], vb=v[a]["def"], **{"def": v[b]["def"]}, d=v[a]["cd"] - v[b]["cd"]) if null else v[a]
for t, X in (("全部", F), ("上位 2 問を除く", F2)):
    for nm, nl in (("本物 (vb 対 def)", 0), ("対照 (def の種違い)", 1)):
        A = list(pairs(X.values(), nl)); m = len(A) / len(X)
        print(t, nm, "いつも続ける", f"{sum(r['d'] for r in A)/m:+.2f}", {f"{n[6:]} k={k}": f"{sum(r['d'] for r in A if Q.RULES[n](r, k))/m:+.2f}" for n in list(Q.RULES)[-2:] for k in (1, 2)}, "後から良い方", f"{sum(max(r['d'],0) for r in A)/m:+.2f}")
M = defaultdict(lambda: defaultdict(dict))
for f in glob.glob(str(S.A / "slow2_20261117/res_MVB_s*.jsonl")):
    for l in open(f): r = json.loads(l); M[r["problem"]][r["seed"]][r["cfg"]] = r["result"]["time"]
q = {p: S.gm([(a["vb"]+1)/(a["def"]+1) for a in v.values() if len(a) == 2]) for p, v in M.items()}
allr = {r["problem"]: r for r in S.R}; act = {p for p in q if p in allr and allr[p]["vb"]["added_all"]}
print("M の束", len(q), f"全体 {S.gm(list(q.values())):.3f} 増える {len(act)} 問 {S.gm([q[p] for p in act]):.3f} 増えない {S.gm([q[p] for p in q if p in allr and p not in act]):.3f} (今回の 612 問にない {[p for p in q if p not in allr]})")
Y = {}
for s, f in ((1, "res.jsonl"), (2, "res_s2.jsonl"), (3, "res_s3.jsonl")):
    for l in open(S.D / f):
        r = json.loads(l)
        if r["problem"] in act and "def" in r: Y[(r["problem"], s)] = r
for n, f in Q.RULES.items():
    for k in (1, 2):
        e = {p: [f(Y[(p, s)], k) for s in (1, 2, 3) if (p, s) in Y] for p in act}
        print(f"{n:18s} k={k} 増える問題の比の見込み {math.exp(mean(math.log(q[p])*mean(e[p]) for p in act)):.3f} 遅い 5 問で続ける種の数", {p: sum(e[p]) for p in sorted(act, key=lambda p: -q[p])[:5]})
print({p: round(q[p], 2) for p in sorted(act, key=lambda p: -q[p])})
for p in ("rentacar", "neos-1456979", "neos-4954672-berkel", "swath3"):
    print(p, [(Y0["vb"]["status"], Y0["def"]["status"], S.closed(Y0,"vb"), S.closed(Y0,"def")) for f in ("res.jsonl","res_s2.jsonl","res_s3.jsonl") for Y0 in map(json.loads, open(S.D/f)) if Y0["problem"]==p])
