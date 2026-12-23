"""P58 の 58 問 × def / s (ENOMOTO_MIP_RR2FIX=s)、4T・300 秒・種 1、版 ee734d6428 のまとめ (HEAD5 の依頼 2026-12-23、HEQ1)。
python3 summ_p58_t4_ds.py。入力 (どれも種 1 の fx_def_t4・fx_s_t4):
- res_fx_t4_s1.jsonl: 13 問のうち P58 に入る 11 問 (HEQ1)
- res_p58rest_t4_s1.jsonl: P58 の残りの前の 32 問 (HEQ1。17 問 + gen-ip054〜rout の 15 問)
- res_p58rest_t4_s1_FKBv.jsonl: 後ろの 15 問 (10teams〜graph20-20-1rand、FKBv)
分け方は summ_fx_t4_ds.py と同じ (最初の根の `end:`・`heur resume check:` の判定の並びと、その最後の結果)。
判定の行が 1 つもない (根で判定まで行かない) ときは、再スタートしないので最後の結果を f と同じに扱う。
比は s 秒 ÷ def 秒 (時間切れは 300 秒のまま)。58 問の比の幾何平均の 95% 区間は、log の比の t 区間で出す。"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs  # noqa: E402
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
for f in ("res_fx_t4_s1.jsonl", "res_p58rest_t4_s1.jsonl", "res_p58rest_t4_s1_FKBv.jsonl"):
    for r in map(json.loads, open(D / f)):
        if r["tag"] in ("fx_def_t4", "fx_s_t4") and r["seed"] == 1 and r["problem"] in probs.PROBS:
            assert r["src"].startswith("ee734d64"), (f, r["src"])
            R[(r["problem"], r["tag"][3:-3])] = r["result"]
P = list(probs.PROBS)
miss = [p for p in P for a in ("def", "s") if (p, a) not in R]
assert not miss, miss
st = lambda x: "" if x["status"] == "optimal" else " (" + x["status"][:4] + ")"
print("落ち", [k for k, v in R.items() if v["status"] not in ("optimal", "time_limit", "infeasible")],
      "食い違い", [p for p in P if R[p, "def"]["status"] == R[p, "s"]["status"] == "optimal"
                   and abs(R[p, "def"]["objective"] - R[p, "s"]["objective"]) > 1e-6 * max(1, abs(R[p, "def"]["objective"]))])
sg = lambda xs: math.exp(sum(math.log(x + 10) for x in xs) / len(xs)) - 10
def ci(rs):
    l = [math.log(x) for x in rs]; n = len(l); m = sum(l) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in l) / (n - 1)) if n > 1 else 0.0
    t = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57}.get(n - 1, 2.0 if n - 1 < 60 else 1.96)
    return math.exp(m), math.exp(m - t * sd / math.sqrt(n)), math.exp(m + t * sd / math.sqrt(n))
g = {"結果が変わった": [], "並びだけ違う": [], "同じ": []}
rows = []
for p in P:
    a, b = (first_root(D / "logs" / f"fx_{t}_t4_{p}_s1_ours.log.gz") for t in ("def", "s"))
    k = "結果が変わった" if (a[-1:] or "f") != (b[-1:] or "f") else ("並びだけ違う" if a != b else "同じ")  # 判定の行がない = 再スタートしない (f と同じ)
    td, ts = R[p, "def"]["time"], R[p, "s"]["time"]
    g[k].append((p, td, ts)); rows.append((p, a, b, td, ts, k))
print("| 問題 | def の判定 | s の判定 | def 秒 | s 秒 | 比 |\n|---|---|---|---|---|---|")
for p, a, b, td, ts, k in rows:
    print(f"| {p} | {a or '-'} | {b or '-'} | {td:.1f}{st(R[p, 'def'])} | {ts:.1f}{st(R[p, 's'])} | {ts / td:.2f}{' *' if k == '結果が変わった' else ''} |")
print()
for k, L in g.items():
    if not L: continue
    m, lo, hi = ci([x[2] / x[1] for x in L])
    print(f"{k}: {len(L)} 問  比の幾何平均 {m:.3f} [{lo:.3f}, {hi:.3f}]  sg10 秒 def {sg([x[1] for x in L]):.2f} / s {sg([x[2] for x in L]):.2f}"
          + ("  問: " + ", ".join(x[0] for x in L) if k != "同じ" else ""))
m, lo, hi = ci([R[p, "s"]["time"] / R[p, "def"]["time"] for p in P])
print(f"58 問: 比の幾何平均 {m:.3f} [{lo:.3f}, {hi:.3f}] (95% t 区間)  sg10 秒 def {sg([R[p, 'def']['time'] for p in P]):.2f} / s {sg([R[p, 's']['time'] for p in P]):.2f}"
      f"  最適 def {sum(R[p, 'def']['status'] == 'optimal' for p in P)} / s {sum(R[p, 's']['status'] == 'optimal' for p in P)}")
