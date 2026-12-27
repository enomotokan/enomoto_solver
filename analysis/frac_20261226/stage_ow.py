"""根だけで終わる A の 18 問の段ごとの秒と手間を、ow の計測の記録 (../removeC_20261224/logs/ow_def_*.log.gz、コミットしない) から並べる。
python3 stage_ow.py [組 (既定 A)]"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; G = sys.argv[1] if len(sys.argv) > 1 else "A"
R = {(r["problem"], r["seed"]): r["result"] for r in map(json.loads, open(D / "res_ow_t1.jsonl")) if r["tag"] == "ow_def"}
P = [p for p in json.load(open(D / "ow_problems.json"))[G] if all((R[p + s, 1].get("nodes") or 0) <= 1 for s in ("", "__q1", "__q2"))]
F = lambda pat, s: [m if isinstance(m, tuple) else (m,) for m in re.findall(pat, s)]
def get(p, sd):
    s = gzip.open(D.parent / "removeC_20261224/logs" / f"ow_def_{p}_s{sd}.log.gz", "rt").read(); r = R[p, sd]; o = {"all": min(r["time"], 60.0)}
    o["probe"] = sum(float(x[0]) for x in F(r"PRELCG P: probing by the LCG.*?\(([\d.]+)s, ticks", s))
    o["probe_t"] = sum(float(x[0]) for x in F(r"PRELCG P: probing by the LCG.*?s, ticks ([\d.e+]+)\)", s)) / 1e9
    o["lcgpre_t"] = sum(float(x[0]) for x in F(r"PRELCG round \d+: budget \S+ ticks.*?used ([\d.e+]+)", s)) / 1e9
    o["fj"] = sum(float(x[0]) for x in F(r"before the first presolve LCG round ([\d.]+)s", s))
    e = F(r"MIP:\s+([\d.]+)s nodes\s+\d+ open.*?lp_iters (\d+).*?heur_iters (\d+)", s)
    o["solve"] = float(e[-1][0]) if e else float("nan"); o["pre"] = o["all"] - o["solve"]; o["lpit"] = int(e[-1][1]) if e else -1
    l = F(r"root LP \S+ \((\d+) iters, ([\d.]+)s\)", s); w = F(r"root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s\)", s)
    o["rlp"] = sum(float(x[2]) for x in w); o["rit"] = sum(int(x[1]) for x in w); o["rlps"] = len(w)
    o["rounds"] = len(F(r"MIP: (cut round \d+: \d+ cuts \(of)", s)); o["restarts"] = len(F(r"(SHRINK root LP end: restart [1-9])", s))
    z = F(r"root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", s); o["size"] = "/".join(z[0]) if z else "-"
    t = F(r"TICKS cpu ([\d.]+) total (\d+) lp (\d+) prop (\d+) sep (\d+) pre (\d+) heur (\d+)", s); o["ticks"] = t[-1] if t else None
    return o
V = (("×1", "", 1), ("種 2", "", 2), ("q1", "__q1", 1), ("q2", "__q2", 1)); O = {(p, n): get(p + s, sd) for p in P for n, s, sd in V}
print(f"{G} の根だけの {len(P)} 問\n\n| 問題 | 腕 | 全体 s | 前処理 s | うち探り s (仕事 1e9) | うち FJ s | 前処理 LCG 仕事 1e9 | 解く段 s | 根の LP s (反復、回数) | カットの回 | 再スタート | 根の LP の行/列/非零 |\n|" + "---|" * 12)
for p in P:
    for n, _, _ in V:
        o = O[p, n]; print(f"| {p} | {n} | {o['all']:.1f} | {o['pre']:.1f} | {o['probe']:.2f} ({o['probe_t']:.2f}) | {o['fj']:.2f} | {o['lcgpre_t']:.2f} | {o['solve']:.1f} | {o['rlp']:.2f} ({o['rit']}, {o['rlps']}) | {o['rounds']} | {o['restarts']} | {o['size']} |")
print("\n| 問題 | (q1・q2 の平均 − ×1) 全体 s | 前処理 | うち探り | 解く段 | うち根の LP |\n|---|---|---|---|---|---|"); S = {}
for p in P:
    d = {k: (O[p, "q1"][k] + O[p, "q2"][k]) / 2 - O[p, "×1"][k] for k in ("all", "pre", "probe", "solve", "rlp")}
    for k in d: S[k] = S.get(k, 0) + (0 if math.isnan(d[k]) else d[k])
    print(f"| {p} | " + " | ".join(f"{x:+.2f}" for x in d.values()) + " |")
print("| 合計 | " + " | ".join(f"{x:+.2f}" for x in S.values()) + " |")
