"""0.3.1 (札 v031、res_ov_t1.jsonl) と今の既定 (札 os_def、res_os_t1.jsonl の ×1・res_oq_t1.jsonl) の、並べ替え q1・q2 の遅れの表。
比は (秒+10) の幾何平均 (解けなければ 60 秒)、幅は問題を選び直す 1 万回の 95%。使い方: python3 sum_ov.py"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for f, k in (("res_ov_t1.jsonl", "v031"), ("res_os_t1.jsonl", "now"), ("res_oq_t1.jsonl", "now")):
    for r in map(json.loads, open(D / f)):
        p, _, v = r["problem"].partition("__")
        if r["seed"] == 1 and r["tag"] in ("v031", "os_def") and v in ("", "q1", "q2"): R[k, p, v] = r["result"]
P = sorted(p for k, p, v in R if k == "v031" and v == "q2")
ok = lambda r: r["status"] == "optimal"
sec = lambda r: (min(r["time"], 60.0) if ok(r) else 60.0) + 10
def ci(x):
    rng = random.Random(1); n = len(x); b = sorted(sum(rng.choices(x, k=n)) / n for _ in range(10000))
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (sum(x) / n, b[250], b[9749]))
lr = lambda k, p, a, b: math.log(sec(R[k, p, a]) / sec(R[k, p, b]))
nm = {"v031": "0.3.1", "now": "今の既定"}
print(f"{len(P)} 問\n\n| 組 | 0.3.1 | 今の既定 | 今 ÷ 0.3.1 (遅れの比) |\n|---|---|---|---|")
for a, b in (("q1", ""), ("q2", ""), ("q2", "q1")):
    print(f"| {a} / {b or '×1'} | {ci([lr('v031', p, a, b) for p in P])} | {ci([lr('now', p, a, b) for p in P])} | {ci([lr('now', p, a, b) - lr('v031', p, a, b) for p in P])} |")
av = lambda k, p: (lr(k, p, "q1", "") + lr(k, p, "q2", "")) / 2
print(f"| q1・q2 の平均 / ×1 | {ci([av('v031', p) for p in P])} | {ci([av('now', p) for p in P])} | {ci([av('now', p) - av('v031', p) for p in P])} |")
print("\n| 解けた数 | ×1 | q1 | q2 |\n|---|---|---|---|")
for k in nm: print(f"| {nm[k]} |", " | ".join(str(sum(ok(R[k, p, v]) for p in P)) for v in ("", "q1", "q2")), "|")
print("\n今の既定 ÷ 0.3.1 の秒 (台が違うので目安):", ", ".join(f"{v or '×1'} {ci([math.log(sec(R['now', p, v]) / sec(R['v031', p, v])) for p in P])}" for v in ("", "q1", "q2")))
bad = []
for p in P:
    o = [(k, v, R[k, p, v]["objective"]) for k in nm for v in ("", "q1", "q2") if ok(R[k, p, v])]
    if o and max(x[2] for x in o) - min(x[2] for x in o) > 1e-6 * max(1, abs(o[0][2])): bad.append((p, o))
    if any(R[k, p, v]["status"] not in ("optimal", "time_limit") for k in nm for v in ("", "q1", "q2")): bad.append((p, "状態", [R[k, p, v]["status"] for k in nm for v in ("", "q1", "q2")]))
print("目的値・状態の食い違い:", bad or "なし")
f = lambda r: (f"{r['time']:.1f}" if ok(r) else "TL") + f"/{r.get('nodes')}"
print("\n| 問題 | 0.3.1 ×1 | q1 | q2 | 今 ×1 | q1 | q2 |\n|---|---|---|---|---|---|---|")
for p in sorted(P, key=lambda p: -max(abs(av("v031", p)), abs(av("now", p)))):
    if max(abs(av("v031", p)), abs(av("now", p))) > 0.15: print(f"| {p} |", " | ".join(f(R[k, p, v]) for k in nm for v in ("", "q1", "q2")), "|")
q = D / "res_ov5_t1.jsonl"
if q.exists():
    print("\n| 台の速さ (今の既定、×1) | この台 秒/節点 | GU3W の台 | 比 |\n|---|---|---|---|"); L = []
    for r in map(json.loads, open(q)):
        a, b = r["result"], R["now", r["problem"], ""]; L.append(math.log(a["time"] / b["time"])); print(f"| {r['problem']} | {f(a)} | {f(b)} | {math.exp(L[-1]):.3f} |")
    print(f"幾何平均 {math.exp(sum(L) / len(L)):.3f}")

# 台の速さをそろえた見方: 0.3.1 の秒を 5 問の比で割って GU3W の台の秒に直し、60 秒を越えたら時間切れとみなす
if q.exists():
    c = math.exp(sum(L) / len(L)); keep = dict(R)
    for p in P:
        for v in ("", "q1", "q2"):
            r = dict(R["v031", p, v]); r["time"] /= c
            if r["time"] > 60: r["status"] = "time_limit"
            R["v031", p, v] = r
    print(f"\n0.3.1 の秒を {c:.3f} で割った見方: q1 / ×1 {ci([lr('v031', p, 'q1', '') for p in P])}、q2 / ×1 {ci([lr('v031', p, 'q2', '') for p in P])}、平均 {ci([av('v031', p) for p in P])}、"
          f"今 ÷ 0.3.1 の遅れの比 (平均) {ci([av('now', p) - av('v031', p) for p in P])}")
    print("解けた数 (0.3.1)", [sum(ok(R["v031", p, v]) for p in P) for v in ("", "q1", "q2")], "、今 ÷ 0.3.1 の秒", ", ".join(f"{v or '×1'} {ci([math.log(sec(R['now', p, v]) / sec(R['v031', p, v])) for p in P])}" for v in ("", "q1", "q2")))
    R.update(keep)
X = {"10teams", "hypothyroid-k1", "graph20-20-1rand"}
print("大きく崩れる 3 問を除いた平均の遅れ: 0.3.1", ci([av("v031", p) for p in P if p not in X]), "、今", ci([av("now", p) for p in P if p not in X]))
for k in nm: print(nm[k], "平均の遅れが 5% より大きい問題", sum(av(k, p) > math.log(1.05) for p in P), "、5% より速い問題", sum(av(k, p) < -math.log(1.05) for p in P))

# HiGHS 1.16.1 (GU3W の res_hg_t1.jsonl) を同じ数え方で並べる
h = D / "res_hg_t1.jsonl"
if h.exists():
    for r in map(json.loads, open(h)):
        p, _, v = r["problem"].partition("__"); x = dict(r["result"]); x["status"] = {"Optimal": "optimal"}.get(x["status"], x["status"]); R["hg", p, v] = x
    print("\nHiGHS:", "、".join(f"{a} / {b or '×1'} {ci([lr('hg', p, a, b) for p in P])}" for a, b in (("q1", ""), ("q2", ""))), "、平均", ci([av("hg", p) for p in P]),
          "、解けた数", [sum(ok(R["hg", p, v]) for p in P) for v in ("", "q1", "q2")], "、5% より遅い・速い", sum(av("hg", p) > math.log(1.05) for p in P), sum(av("hg", p) < -math.log(1.05) for p in P))
    print("遅れの差 (平均): 0.3.1 ÷ HiGHS", ci([av("v031", p) - av("hg", p) for p in P]), "、今 ÷ HiGHS", ci([av("now", p) - av("hg", p) for p in P]))
    print("状態:", {R["hg", p, v]["status"] for p in P for v in ("", "q1", "q2")})
