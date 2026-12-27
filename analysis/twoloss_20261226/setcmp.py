"""unitcal_7: 根のノードの強分枝の後までに固定した 0-1 列の組を列ごとに照合: python3 setcmp.py <bm_s{種}.txt・bdo_s{種}.* の置き場>
HiGHS は最適解を渡さない走で、木の最初の分離まで (HIGHS_BDTRACE)。当方は打ち切り値つきで、根のノードの直後 (BD_DUMP)"""
import sys
S = sys.argv[1]
def ours(s, n): return {int(t[0]): (float(t[2]), float(t[3])) for t in map(str.split, open(f"{S}/bdo_s{s}.0.{n}")) if t[1] == "1"}
sol = [float(x) for x in open(S + "/uc7.sol")]; A = {}
for s in (1, 2):
    H = {}
    for l in open(f"{S}/bm_s{s}.txt"):
        t = l.split()
        if t[0] != "=" and t[1] == "1": H.setdefault(int(t[0]), (1 if t[2] == "0" else 0, t[9]))
    a, b = ours(s, "presolve_end"), ours(s, "after_root_node"); O = {j: int(b[j][0]) for j in b if b[j][0] >= b[j][1] and a[j][0] < a[j][1]}; P = {j for j in a if a[j][0] >= a[j][1]}; A[s] = O
    T = {j for j, v in H.items() if v[1][0] == "T"}; Tsb = {j for j, v in H.items() if v[1] in ("Tsb", "Tnode")}
    print(f"種 {s}: HiGHS 全部 {len(H)}、うち木の最初の分離まで {len(T)} (強分枝・ノード {len(Tsb)})。当方 根のノードの後まで {len(O)}。両方 {len(set(O) & set(H))}、当方だけ {len(set(O) - set(H))}、HiGHS だけ {len(set(H) - set(O) - P)} (うち強分枝・ノード {len(Tsb - set(O) - P)})、値の食い違い {sum(H[j][0] != O[j] for j in O if j in H)}")
print("当方の種 1・2 の共通", len(set(A[1]) & set(A[2])))
