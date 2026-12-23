"""ROOTRESTART2 の直し WS (ENOMOTO_MIP_RR2FIX=WS、版 66ad4fb567) と既定 (def、ee734d6428) の 4T・300 秒・13 問・種 1〜3 (HEAD5 の依頼 2026-12-23、HEQ1)。
python3 summ_fx_t4_dWS.py。分け方は summ_fx_t4_ds.py と同じ (最初の根の `end:`・`heur resume check:` の判定の並び、と最後の結果)。
WS の版は既定の道筋を変えないので、def は res_fx_t4_s{1,2,3}.jsonl の fx_def_t4 の行を使い回す (GcYE)。s の列は参考。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
DEC = re.compile(r"^MIP: ROOTRESTART2 (end|heur resume check): .*-> restart (true|false)")
def first_root(f):
    seq = []
    for l in gzip.open(f, "rt", errors="replace"):
        m = DEC.match(l)
        if m:
            seq.append(m.group(2)[0])
            if m.group(1) == "end": break
    return "".join(seq)
R = {}
for s in (1, 2, 3):
    for f in (f"res_fx_t4_s{s}.jsonl", f"res_fx_t4_s{s}_WS.jsonl"):
        for r in map(json.loads, open(D / f)):
            if r["tag"] in ("fx_def_t4", "fx_s_t4", "fx_WS_t4"): R[(r["problem"], s, r["tag"][3:-3])] = r["result"]
P = sorted({k[0] for k in R})
assert all((p, s, a) in R for p in P for s in (1, 2, 3) for a in ("def", "s", "WS"))
sg = lambda xs: math.exp(sum(math.log(x + 10) for x in xs) / len(xs)) - 10
gm = lambda xs: math.exp(sum(math.log(x) for x in xs) / len(xs))
st = lambda x: "" if x["status"] == "optimal" else " (" + x["status"][:4] + ")"
bad = [p for p in P if len({round(v["objective"], 4) for k, v in R.items() if k[0] == p and v["status"] == "optimal"}) > 1]
print("落ち", [k for k, v in R.items() if v["status"] not in ("optimal", "time_limit", "infeasible")], "食い違い", bad)
print("| 問題 | 種 | def の判定 | WS の判定 | def 秒 | WS 秒 | 比 | (s 秒) |\n|---|---|---|---|---|---|---|---|")
g = {"結果が変わった": [], "並びだけ違う": [], "同じ": []}
for p in P:
    for s in (1, 2, 3):
        a = first_root(D / "logs" / f"fx_def_t4_{p}_s{s}_ours.log.gz"); b = first_root(D / "logs" / f"fx_WS_t4_{p}_s{s}_ours.log.gz")
        k = "結果が変わった" if a[-1:] != b[-1:] else ("並びだけ違う" if a != b else "同じ")
        td, tw = R[p, s, "def"]["time"], R[p, s, "WS"]["time"]
        g[k].append((p, s, td, tw))
        print(f"| {p} | {s} | {a or '-'} | {b or '-'} | {td:.1f}{st(R[p, s, 'def'])} | {tw:.1f}{st(R[p, s, 'WS'])} | {tw / td:.2f}{' *' if k == '結果が変わった' else ''} | {R[p, s, 's']['time']:.1f} |")
print()
for k, L in g.items():
    if L: print(f"{k}: {len(L)} 組  比の幾何平均 {gm([x[3] / x[2] for x in L]):.3f}  sg10 秒 def {sg([x[2] for x in L]):.2f} / WS {sg([x[3] for x in L]):.2f}" + ("  組: " + ", ".join(f"{p}/{s}" for p, s, *_ in L) if k == "結果が変わった" else ""))
for s in (1, 2, 3):
    print(f"種 {s}: sg10 秒 def {sg([R[p, s, 'def']['time'] for p in P]):.2f} / s {sg([R[p, s, 's']['time'] for p in P]):.2f} / WS {sg([R[p, s, 'WS']['time'] for p in P]):.2f}"
          f"  最適 def {sum(R[p, s, 'def']['status'] == 'optimal' for p in P)} / s {sum(R[p, s, 's']['status'] == 'optimal' for p in P)} / WS {sum(R[p, s, 'WS']['status'] == 'optimal' for p in P)}")
a3 = lambda a: [R[p, s, a]["time"] for p in P for s in (1, 2, 3)]
print(f"39 組: sg10 秒 def {sg(a3('def')):.2f} / s {sg(a3('s')):.2f} / WS {sg(a3('WS')):.2f}  比の幾何平均 WS/def {gm([w / d for w, d in zip(a3('WS'), a3('def'))]):.3f}, s/def {gm([w / d for w, d in zip(a3('s'), a3('def'))]):.3f}")
