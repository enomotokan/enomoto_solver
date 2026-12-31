"""NODECAP_FIX の 4T の表 (python3 nodecap_fix_t4.py [結果 印])。切られた LP は全スレッドの NODECAPLP の行から数え、秒の割合の分母は 4 × 走の秒"""
import gzip, json, re, sys
F, PRE = (sys.argv[1:3] if len(sys.argv) > 2 else ("res14t4.jsonl", "n14t4"))
import split
for p, v in json.load(open("../rel240g_20261228/solu.json")).items():
    if v.get("value") is not None: split.Z.setdefault(p, float(v["value"]))
g = lambda p, v: "—" if v is None or abs(float(v)) == float("inf") else f"{split.g(p, float(v)):.4f}"
print("| 問題 | 並び・種 | 腕 | 切られた | 解き直しも切られた | 飛ばした・戻した | 切られた LP の秒% | 下界の g | 解の g | ノード | 状態・秒 |\n|---|---|---|---|---|---|---|---|---|---|---|")
S = {}; K = {}
for r in sorted(map(json.loads, open(F)), key=lambda r: (r["p"], r["q"], r["arm"].split("@")[1], r["arm"])):
    L = [l for l in gzip.open(f"logs/{r['p']}_q{r['q']}_{r['arm']}.log.gz", "rt", errors="replace") if "NODECAPLP" in l]
    M = [m for m in (re.search(r" cut 1(\d) .* s \S+ / (\S+) lim_it .* fix (\S) ", l) for l in L) if m]
    pc = 100 * sum(float(m[2]) for m in M) / (4 * r["time"]); a = r["arm"][len(PRE):].split("@")[0]; S.setdefault(a, []).append(pc)
    sd = r['arm'].split('@')[1]; K.setdefault((r['p'], r['q'], sd), {})[a] = (sum(m[3] in 'rb' for m in M), g(r['p'], r['bound']), g(r['p'], r['objective']))
    print(f"| {r['p']} | q{r['q']}・{sd} | {a} | {len(M)} | {sum(m[1] == '1' for m in M)} | {sum(m[3] == 'r' for m in M)}・{sum(m[3] == 'b' for m in M)} | {pc:.1f} | {g(r['p'], r['bound'])} | {g(r['p'], r['objective'])} | {r['nodes']} | {r['status']} {r['time']:.0f} |")
print(); [print(f"- {a}: 切られた LP の秒の平均 {sum(x)/len(x):.1f}%") for a, x in S.items()]

v = lambda x: 9.0 if x == "—" else float(x)
for name, on in (("直しが働いた組", True), ("働かなかった組 (揺れの目安)", False)):
    C = [c for c in K.values() if len(c) == 2 and (c["rb"][0] > 0) == on]; w = lambda i, s: sum(s * (v(c["rb"][i]) - v(c["def"][i])) > 1e-3 for c in C)
    print(f"- {name}: {len(C)} 組、下界 良い {w(1, -1)}・悪い {w(1, 1)}、解 良い {w(2, -1)}・悪い {w(2, 1)}")
