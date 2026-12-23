"""ROOTRESTART2 の直し WS と既定 (def66) を同じ版 66ad4fb567 で比べる。summ_fx_t4_dWS.py (def は ee734d6428、版の差が混ざる) の直し。
元の説明: WS (ENOMOTO_MIP_RR2FIX=WS、版 66ad4fb567) と既定 (def、ee734d6428) の 4T・300 秒・13 問・種 1〜3 (HEAD5 の依頼 2026-12-23、HEQ1)。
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
    for f in (f"res_fx_t4_s{s}.jsonl", f"res_fx_t4_s{s}_WS.jsonl", f"res_fx_t4_s{s}_def66.jsonl"):
        for r in map(json.loads, open(D / f)):
            if r["tag"] in ("fx_def_t4", "fx_s_t4", "fx_WS_t4", "fx_def66_t4"): R[(r["problem"], s, r["tag"][3:-3])] = r["result"]
P = sorted({k[0] for k in R})
assert all((p, s, a) in R for p in P for s in (1, 2, 3) for a in ("def", "s", "WS", "def66"))
sg = lambda xs: math.exp(sum(math.log(x + 10) for x in xs) / len(xs)) - 10
gm = lambda xs: math.exp(sum(math.log(x) for x in xs) / len(xs))
st = lambda x: "" if x["status"] == "optimal" else " (" + x["status"][:4] + ")"
bad = [p for p in P if len({round(v["objective"], 4) for k, v in R.items() if k[0] == p and v["status"] == "optimal"}) > 1]
print("落ち", [k for k, v in R.items() if v["status"] not in ("optimal", "time_limit", "infeasible")], "食い違い", bad)
print("| 問題 | 種 | def66 の判定 | WS の判定 | def66 秒 | WS 秒 | WS/def66 | (def ee73 秒) | (s ee73 秒) |\n|---|---|---|---|---|---|---|---|---|")
g = {"結果が変わった": [], "並びだけ違う": [], "同じ": []}
for p in P:
    for s in (1, 2, 3):
        a = first_root(D / "logs" / f"fx_def66_t4_{p}_s{s}_ours.log.gz"); b = first_root(D / "logs" / f"fx_WS_t4_{p}_s{s}_ours.log.gz")
        k = "結果が変わった" if a[-1:] != b[-1:] else ("並びだけ違う" if a != b else "同じ")
        td, tw = R[p, s, "def66"]["time"], R[p, s, "WS"]["time"]
        g[k].append((p, s, td, tw))
        print(f"| {p} | {s} | {a or '-'} | {b or '-'} | {td:.1f}{st(R[p, s, 'def66'])} | {tw:.1f}{st(R[p, s, 'WS'])} | {tw / td:.2f}{' *' if k == '結果が変わった' else ''} | {R[p, s, 'def']['time']:.1f} | {R[p, s, 's']['time']:.1f} |")
print()
for k, L in g.items():
    if L: print(f"{k}: {len(L)} 組  比の幾何平均 {gm([x[3] / x[2] for x in L]):.3f}  sg10 秒 def66 {sg([x[2] for x in L]):.2f} / WS {sg([x[3] for x in L]):.2f}" + ("  組: " + ", ".join(f"{p}/{s}" for p, s, *_ in L) if k == "結果が変わった" else ""))
for s in (1, 2, 3):
    print(f"種 {s}: sg10 秒 66 版 def66 {sg([R[p, s, 'def66']['time'] for p in P]):.2f} / WS {sg([R[p, s, 'WS']['time'] for p in P]):.2f}  (ee73 版 def {sg([R[p, s, 'def']['time'] for p in P]):.2f} / s {sg([R[p, s, 's']['time'] for p in P]):.2f})"
          f"  最適 def66 {sum(R[p, s, 'def66']['status'] == 'optimal' for p in P)} / WS {sum(R[p, s, 'WS']['status'] == 'optimal' for p in P)} (def {sum(R[p, s, 'def']['status'] == 'optimal' for p in P)} / s {sum(R[p, s, 's']['status'] == 'optimal' for p in P)})")
a3 = lambda a: [R[p, s, a]["time"] for p in P for s in (1, 2, 3)]
print(f"39 組 (同じ版どうし): 66 版 WS/def66 比の幾何平均 {gm([w / d for w, d in zip(a3('WS'), a3('def66'))]):.3f} (sg10 {sg(a3('def66')):.2f} → {sg(a3('WS')):.2f})、ee73 版 s/def {gm([w / d for w, d in zip(a3('s'), a3('def'))]):.3f} (sg10 {sg(a3('def')):.2f} → {sg(a3('s')):.2f})")
print(f"版の差 (既定どうし): def66/def 比の幾何平均 {gm([w / d for w, d in zip(a3('def66'), a3('def'))]):.3f}")
print()
print("注 (2026-12-23 HEAD5 の指示で書き添え):")
print("- def66/def の 1.112 は版の差ではない。HNG2 の切り分けでは、1T は道筋が一致した (eil33-2・mik-250・neos-911970・blend2)。")
print("  4T の eil33-2 を交互に 4 回ずつ回すと 1.05 [0.90, 1.23] で、揺れの幅だった。WS/def66 の比較はそのまま使える。")
print("- 回した時期 (UTC、結果の行の at)。def (ee73 版) と def66 は時期が違い、間にコンテナの再起動を挟む。")
print("  - def (ee734d6428): 12-23 01:14〜04:26。種 1 は再起動の前の台、種 2・3 は再起動の後の台。")
print("  - WS (66ad4fb567): 12-23 05:17〜06:16。")
print("  - def66 (66ad4fb567): 12-23 06:38〜07:43。")
print("- 台: 結果の行に CPU を残していない。def66 を回した後の台は Intel Xeon @ 2.10GHz (/proc/cpuinfo)。")
print("  再起動の前の台の周波数は記録がない (HEAD5 の言う 2.1 / 2.3 GHz のどちらかは確かめられない)。")
