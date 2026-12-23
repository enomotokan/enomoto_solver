"""ROOTRESTART2 の直し s (ENOMOTO_MIP_RR2FIX=s) と既定 (def) の 4T・300 秒・種 1〜3 をまとめる (HEAD5 の依頼 2026-12-23、HEQ1)。
python3 summ_fx_t4_ds.py。入力は res_fx_t4_s{1,2,3}.jsonl の fx_def_t4・fx_s_t4 の行と logs/fx_{def,s}_t4_<問題>_s<種>_ours.log.gz。
- 判定が変わったか: s が変えるのは `ROOTRESTART2 end:` と `ROOTRESTART2 heur resume check:` の縮む割合だけ。最初の根
  (ログの初めから最初の `end:` の行まで) にあるこの 2 種の判定の結果 (t/f) の並びを def と s で比べ、違えば「変わった」とする。
- 比は s の秒 ÷ def の秒 (時間切れは 300 秒のまま)。組ごとの比の幾何平均と、sg10 秒の比を出す。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
DEC = re.compile(r"^MIP: ROOTRESTART2 (end|heur resume check): .*shrink ([0-9.eE+-]+) .*-> restart (true|false)")
def first_root(f):
    seq = []; sh = []
    for l in gzip.open(f, "rt", errors="replace"):
        m = DEC.match(l)
        if m:
            seq.append(m.group(3)[0]); sh.append(float(m.group(2)))
            if m.group(1) == "end": break
    return "".join(seq), sh
R = {}
for s in (1, 2, 3):
    for r in map(json.loads, open(D / f"res_fx_t4_s{s}.jsonl")):
        if r["tag"] in ("fx_def_t4", "fx_s_t4"): R[(r["problem"], s, r["tag"][3:-3])] = r["result"]
P = sorted({k[0] for k in R})
sg = lambda xs: math.exp(sum(math.log(x + 10) for x in xs) / len(xs)) - 10
gm = lambda xs: math.exp(sum(math.log(x) for x in xs) / len(xs))
grp = {"変わった": [], "変わらない": []}
print("| 問題 | 種 | def の判定 | s の判定 | def 秒 | s 秒 | 比 |\n|---|---|---|---|---|---|---|")
for p in P:
    for s in (1, 2, 3):
        a, b = (first_root(D / "logs" / f"fx_{t}_t4_{p}_s{s}_ours.log.gz")[0] for t in ("def", "s"))
        td, ts = R[p, s, "def"]["time"], R[p, s, "s"]["time"]
        st = lambda x: "" if x["status"] == "optimal" else " (" + x["status"][:4] + ")"
        g = "変わった" if a != b else "変わらない"
        grp[g].append((p, s, td, ts))
        print(f"| {p} | {s} | {a or '-'} | {b or '-'} | {td:.1f}{st(R[p, s, 'def'])} | {ts:.1f}{st(R[p, s, 's'])} | {ts / td:.2f}{' *' if g == '変わった' else ''} |")
print()
for g, L in grp.items():
    if not L: continue
    print(f"{g}: {len(L)} 組 ({len({x[0] for x in L})} 問)  比の幾何平均 {gm([x[3] / x[2] for x in L]):.3f}  sg10 秒 def {sg([x[2] for x in L]):.2f} / s {sg([x[3] for x in L]):.2f}"
          f" (比 {sg([x[3] for x in L]) / sg([x[2] for x in L]):.3f})  最適 def {sum(R[p, s, 'def']['status'] == 'optimal' for p, s, *_ in L)} / s {sum(R[p, s, 's']['status'] == 'optimal' for p, s, *_ in L)}")
    print("  組:", ", ".join(f"{p}/{s}" for p, s, *_ in L))
for s in (1, 2, 3):
    print(f"種 {s}: sg10 秒 def {sg([R[p, s, 'def']['time'] for p in P]):.2f} / s {sg([R[p, s, 's']['time'] for p in P]):.2f}  最適 def {sum(R[p, s, 'def']['status'] == 'optimal' for p in P)} / s {sum(R[p, s, 's']['status'] == 'optimal' for p in P)}")
# 厳しい分け方: 最初の根の終わりの結果 (並びの最後の t/f = 再スタートしたか) が def と s で違う組だけを「結果が変わった」とする
print()
g2 = {"結果が変わった": [], "結果は同じ": []}
for p in P:
    for s in (1, 2, 3):
        a, b = (first_root(D / "logs" / f"fx_{t}_t4_{p}_s{s}_ours.log.gz")[0] for t in ("def", "s"))
        g2["結果が変わった" if a[-1:] != b[-1:] else "結果は同じ"].append((p, s, R[p, s, "def"]["time"], R[p, s, "s"]["time"]))
for g, L in g2.items():
    print(f"{g}: {len(L)} 組 ({len({x[0] for x in L})} 問)  比の幾何平均 {gm([x[3] / x[2] for x in L]):.3f}  sg10 秒 def {sg([x[2] for x in L]):.2f} / s {sg([x[3] for x in L]):.2f}"
          f" (比 {sg([x[3] for x in L]) / sg([x[2] for x in L]):.3f})")
    if g == "結果が変わった": print("  組:", ", ".join(f"{p}/{s}" for p, s, *_ in L))
