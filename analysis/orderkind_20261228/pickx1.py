"""×1 の損の確かめ (後半) の問題選び。python3 pickx1.py list → 240 問の名前 / python3 pickx1.py <門の行のファイル> → problems_x1.json・jobs_x1_t1.json
候補 = benchmark の 240 問 (rel240e_20261218/problems.json の all) のうち、×1 で門が開き、既定が 60 秒以内に解け (objub_20261226/res_kscan.jsonl、1T・種 1・60 秒)、
P58・組 A・確認の 29 問のどれにも無い物。15 問を超えたら乱数 (種 1) で 15 問。"""
import gzip, json, random, re, sys
B = json.load(open("../rel240e_20261218/problems.json"))["all"]
if sys.argv[1] == "list": print("\n".join(B)); sys.exit()
G = {}
for l in open(sys.argv[1]):
    m = re.search(r"shuffled \S+; (\w+)", l); G[l.split()[0]] = m and m[1]
K = {r["problem"]: r["result"] for r in map(json.loads, open("../objub_20261226/res_kscan.jsonl"))}
H = json.load(open("decide_h.json")); C = json.load(open("problems_conf.json")); used = {q.split("__")[0] for q in H} | set(C)
ok = lambda p: p in K and K[p]["status"].lower() == "optimal"
O = [p for p in B if G.get(p) == "open"]; S = [p for p in B if ok(p)]
print("240 問: 門の判断が出た", sum(bool(G.get(p)) for p in B), "×1 で開いた", len(O), "60 秒の記録あり", sum(p in K for p in B), "60 秒以内", len(S), "そのうち開いた", sum(p in O for p in S))
print("判断が出ない", [p for p in B if not G.get(p)]); print("開いた", O)
N = sorted(p for p in O if ok(p) and p not in used); print("候補", len(N), N); print("開いたが 60 秒の記録が無い", [p for p in O if p not in K]); print("開いて 60 秒で解けない", [p for p in O if p in K and not ok(p)])
if len(N) > 15: N = sorted(random.Random(1).sample(N, 15))
L = "../removeC_20261224/logs/kc_h_%s_s1.log.gz"  # 29 問には 240 問に無い物もあるので、確認の計測のログの門の行を使う
R8 = [p for p in C if re.search(r"REORDER h gate:.*; open", gzip.open(L % p, "rt").read())]; print("確認の 29 問で開いた", len(R8), R8)
A = [("kx_def", {}), ("kx_h", {"ENOMOTO_MIP_REORDER": "h"})]; J = []
for ps, sd in ((R8, (2, 3, 4, 5)), (N, (1, 2))):
    for k in sd:
        for i, p in enumerate(ps): J += [[p, k, 60, t, {"THREADS": 1, **e}] for t, e in (A if (i + k) % 2 else A[::-1])]
json.dump({"r8": R8, "new": N, "solved240": S, "open240": O}, open("problems_x1.json", "w"), indent=0); json.dump(J, open("jobs_x1_t1.json", "w")); print("本数", len(J))
