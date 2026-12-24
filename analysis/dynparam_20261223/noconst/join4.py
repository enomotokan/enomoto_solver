"""P58 58 問ぶんの 300 秒の行を組む: python3 join4.py <種> <前の結果 (NC2)> <測り足し (NC4)> <出力>
測り足しに入れなかった問題は、前の束でも道筋が既定と同じ (かつ 120 秒内に終わる) ので前の 3 腕の行を札 NC4 に替えて使い回す。
測り足した問題のうち回さなかった腕 (道筋が既定と同じ) は、隣で測り直した既定の行の写し (比 1) にする。写した行には reused を付ける。"""
import json, sys
s = int(sys.argv[1]); rd = lambda f: [r for r in map(json.loads, open(f)) if r["seed"] == s]
N = {(r["problem"], r["tag"][4:]): r for r in rd(sys.argv[3]) if r["tag"].startswith("NC4_")}
O = {(r["problem"], r["tag"][4:]): r for r in rd(sys.argv[2]) if r["tag"].startswith("NC2_")}
new = {p for p, _ in N}; J = {j[0] for j in json.load(open(f"jobs4_s{s}.json"))}
if new != J: print("注意: まだ測っていない問題", sorted(J - new))
out = []
for (p, a), r in O.items():
    if p in J and p not in new: continue
    if p not in J: x = dict(r, reused="NC2")
    elif (p, a) in N: x = N[p, a]
    else: x = dict(N[p, "def"], reused="def")
    out.append(dict(x, tag="NC4_" + a))
open(sys.argv[4], "w").write("".join(json.dumps(r) + "\n" for r in out)); print(len(out), "行", sum("reused" in r for r in out), "行は使い回し")
