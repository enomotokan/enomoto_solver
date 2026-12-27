"""P58 の外の並べ替えの対照 (README_ow.md) の集計。札 ow_def (res_ow_t1.jsonl) と ow_hg (res_owhg_t1.jsonl)。
比は (秒+10) の幾何平均 (解けなければ 60 秒)、幅は問題を選び直す 1 万回の 95%。使い方: python3 sum_ow.py"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}; J = json.load(open(D / "ow_problems.json"))
for f, k in (("res_ow_t1.jsonl", "en"), ("res_owhg_t1.jsonl", "hg")):
    for r in map(json.loads, open(D / f)):
        if r["tag"] not in ("ow_def", "ow_hg"): continue
        p, _, v = r["problem"].partition("__"); x = dict(r["result"]); x["status"] = {"Optimal": "optimal", "Time limit reached": "time_limit"}.get(x["status"], x["status"])
        R[k, p, v or ("s2" if r["seed"] == 2 else "")] = x
ok = lambda r: r["status"] == "optimal" and r["time"] <= 60
sec = lambda r: (r["time"] if ok(r) else 60.0) + 10
def ci(x):
    rng = random.Random(1); n = len(x); b = sorted(sum(rng.choices(x, k=n)) / n for _ in range(10000))
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (sum(x) / n, b[250], b[9749]))
L = lambda k, p, v: math.log(sec(R[k, p, v]))
q = lambda k, p: (L(k, p, "q1") + L(k, p, "q2")) / 2
av = lambda k, p: q(k, p) - L(k, p, "")
av2 = lambda p: q("en", p) - (L("en", p, "") + L("en", p, "s2")) / 2
V = [("en", v) for v in ("", "s2", "q1", "q2")] + [("hg", v) for v in ("", "q1", "q2")]
f = lambda r: (f"{r['time']:.1f}" if ok(r) else "TL") + f"/{r.get('nodes')}"
for g in ("A", "B"):
    P = [p for p in J[g] if all((k, p, v) in R for k, v in V)]
    if not P: continue
    print(f"\n## {g} 組 ({len(P)} / {len(J[g])} 問)\n\n| 比 | ENOMOTO | HiGHS | 差 |\n|---|---|---|---|")
    for a in ("q1", "q2"): print(f"| {a} / ×1 | " + " | ".join([ci([L(k, p, a) - L(k, p, "") for p in P]) for k in ("en", "hg")] + [ci([L("en", p, a) - L("en", p, "") - L("hg", p, a) + L("hg", p, "") for p in P])]) + " |")
    print(f"| **q1・q2 の平均 / ×1** | {ci([av('en', p) for p in P])} | {ci([av('hg', p) for p in P])} | {ci([av('en', p) - av('hg', p) for p in P])} |")
    print(f"| ×1 種 2 / ×1 種 1 | {ci([L('en', p, 's2') - L('en', p, '') for p in P])} | | |\n| q の平均 / ×1 種 1・2 の平均 | {ci([av2(p) for p in P])} | {ci([av('hg', p) for p in P])} | {ci([av2(p) - av('hg', p) for p in P])} |")
    print("\n解けた数:", "、".join(f"{'ENOMOTO' if k == 'en' else 'HiGHS'} {v or '×1'} {sum(ok(R[k, p, v]) for p in P)}" for k, v in V))
    print("5% より遅い・速い問題:", "、".join(f"{k} {sum(av(k, p) > math.log(1.05) for p in P)}・{sum(av(k, p) < -math.log(1.05) for p in P)}" for k in ("en", "hg")))
    print("ENOMOTO / HiGHS の秒:", "、".join(f"{v or '×1'} {ci([L('en', p, v) - L('hg', p, v) for p in P])}" for v in ("", "q1", "q2")))
    bad = []
    for p in P:
        o = [(k, v, R[k, p, v]["objective"]) for k, v in V if ok(R[k, p, v])]
        if o and max(x[2] for x in o) - min(x[2] for x in o) > 1e-6 * max(1, abs(o[0][2])): bad.append((p, o))
        if any(R[k, p, v]["status"] not in ("optimal", "time_limit") for k, v in V): bad.append((p, "状態", [R[k, p, v]["status"] for k, v in V]))
    print("目的値・状態の食い違い (1e-6):", bad or "なし")
    print("\n| 問題 | ×1 | 種 2 | q1 | q2 | HiGHS ×1 | q1 | q2 | 遅れ |\n|---|---|---|---|---|---|---|---|---|")
    for p in sorted(P, key=lambda p: -av("en", p)): print(f"| {p} |", " | ".join(f(R[k, p, v]) for k, v in V), f"| {math.exp(av('en', p)):.2f} |")

# B と A の遅れの比 (組ごとに問題を選び直す)
import statistics as st
a, b = ([av("en", p) for p in J[g] if ("hg", p, "q2") in R] for g in "AB")
if a and b:
    rng = random.Random(1); z = sorted(st.fmean(rng.choices(b, k=len(b))) - st.fmean(rng.choices(a, k=len(a))) for _ in range(10000))
    print("\nB ÷ A の遅れの比: %.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (st.fmean(b) - st.fmean(a), z[250], z[9749])))
    # A で ENOMOTO の根だけで終わる問題 (×1・q1・q2 とも 1 節点以下) と、木に入る問題
    for g in "AB":
        for nmx, t in (("根だけ", True), ("木あり", False)):
            x = [p for p in J[g] if all((R["en", p, v].get("nodes") or 0) <= 1 for v in ("", "q1", "q2")) == t]
            print(f"{g} {nmx} {len(x)} 問: 遅れ {ci([av('en', p) for p in x])}、種 2 {ci([L('en', p, 's2') - L('en', p, '') for p in x])}")
top = sorted(J["A"] + J["B"], key=lambda p: -av("en", p) if ("hg", p, "q2") in R else 0)[:10]
print("\n遅れの大きい 10 問 (行だけ・列だけの腕に使う):", ", ".join(top))
