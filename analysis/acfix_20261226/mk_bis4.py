"""mushroom-best 4T の二分 (12/24 の版 1cab956e30 から 8ecb9520ca までに既定になったものを札で戻す)。
python3 mk_bis4.py 組の名前... -> jobs_bis4.json (種 1〜5、種ごとに腕を続けて)。判定は 5 種の中央値。
組: a1 根・カットのループ・時計、a2 分枝・解探し・サブ MIP、b1 前処理・決め打ち (NOCONST)、b2 根の LP・受け取り・衝突。"""
import json, os, sys
G = {
 "a1": {"ENOMOTO_MIP_RR2FIX": "WS", "ENOMOTO_MIP_FACEEFF2": "0", "ENOMOTO_MIP_SEPCLK": "0", "ENOMOTO_MIP_RMCUT": "0", "ENOMOTO_MIP_BASIS_BACK": "0", "ENOMOTO_MIP_LPCAPTICK": "0"},
 "a2": {"ENOMOTO_MIP_TREERR": "0", "ENOMOTO_MIP_SCIPGATE": "0", "ENOMOTO_MIP_RMB5": "0", "ENOMOTO_MIP_SUBCOMPACT": "0", "ENOMOTO_MIP_SUBFIX_SAMEC": "0", "ENOMOTO_MIP_SB_FRESH_LU": "0", "ENOMOTO_MIP_VB01TICK": "0"},
 "b1": {"ENOMOTO_MIP_NOCONST": "0", "ENOMOTO_MIP_PAIRROW": "0", "ENOMOTO_MIP_CLQEXT_COVERED": "0", "ENOMOTO_MIP_PENTIER": "0"},
 "b2": {"ENOMOTO_MIP_ROOTLP_CRASH": "0", "ENOMOTO_MIP_POLISH_ROOT": "0", "ENOMOTO_MIP_LCGOBJSTEP": "o", "ENOMOTO_MIP_TAINTANA": "0", "ENOMOTO_MIP_POLISH_KEEP": "0", "ENOMOTO_T_MIP_INT_ROWERR": "1",
        "ENOMOTO_T_DUAL_TOL_NOISE": "0", "ENOMOTO_T_PRICE_DROP": "0", "ENOMOTO_T_MIP_FEASABS": "0", "ENOMOTO_T_ROWERR_FOLD": "0", "ENOMOTO_T_MIP_ROWERR_LP": "0"},
}
# 札の名前 (ENOMOTO_MIP_ などを除いた形) でも、1 つずつの組として使える
for g in list(G.values()):
    for k, v in g.items(): G.setdefault(k.replace("ENOMOTO_T_MIP_", "").replace("ENOMOTO_T_", "").replace("ENOMOTO_MIP_", ""), {k: v})
J = []
for s in map(int, os.environ.get("SEEDS", "1,2,3,4,5").split(",")):
    arms = sys.argv[1:] if s % 2 else sys.argv[:0:-1]
    for a in arms:
        e = {"THREADS": "4"}
        for g in a.split("+"): e.update(G[g] if g != "def" else {})
        J.append(["mushroom-best", "ours", s, 600, "bis_" + a.replace("+", "") + "_t4", e])
json.dump(J, open(os.environ.get("OUTJ", "jobs_bis4.json"), "w"))
print(len(J), sorted({j[4] for j in J}))
