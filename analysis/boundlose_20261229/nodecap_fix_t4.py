"""NODECAP_FIX の 4T の表 (python3 nodecap_fix_t4.py)。切られた LP は全スレッドの NODECAPLP の行から数え、秒の割合の分母は 4 × 走の秒"""
import gzip, json, re
import split
for p, v in json.load(open("../rel240g_20261228/solu.json")).items():
    if v.get("value") is not None: split.Z.setdefault(p, float(v["value"]))
g = lambda p, v: "—" if v is None or abs(float(v)) == float("inf") else f"{split.g(p, float(v)):.4f}"
print("| 問題 | 腕 | 切られた | 解き直しも切られた | 飛ばした・戻した | 切られた LP の秒% | 下界の g | 解の g | ノード | 状態・秒 |\n|---|---|---|---|---|---|---|---|---|---|")
S = {}
for r in sorted(map(json.loads, open("res14t4.jsonl")), key=lambda r: (r["p"], r["arm"])):
    L = [l for l in gzip.open(f"logs/{r['p']}_q0_{r['arm']}.log.gz", "rt", errors="replace") if "NODECAPLP" in l]
    M = [m for m in (re.search(r" cut 1(\d) .* s \S+ / (\S+) lim_it .* fix (\S) ", l) for l in L) if m]
    pc = 100 * sum(float(m[2]) for m in M) / (4 * r["time"]); a = r["arm"][5:].split("@")[0]; S.setdefault(a, []).append(pc)
    print(f"| {r['p']} | {a} | {len(M)} | {sum(m[1] == '1' for m in M)} | {sum(m[3] == 'r' for m in M)}・{sum(m[3] == 'b' for m in M)} | {pc:.1f} | {g(r['p'], r['bound'])} | {g(r['p'], r['objective'])} | {r['nodes']} | {r['status']} {r['time']:.0f} |")
print(); [print(f"- {a}: 切られた LP の秒の平均 {sum(x)/len(x):.1f}%") for a, x in S.items()]
