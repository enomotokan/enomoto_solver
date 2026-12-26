"""次の束の候補の 1T の仕事 (120 秒、手間で比べる、4 並列): python3 mk_k.py。基準 k0 = 既定の 21 個 + 13 個 (どちらの版でも同じ形になるよう 13 個も書く)。
1 段目 (jobs_k_smoke.json): 2 問と、候補の多い問題で ropkeep の動きを見る。2 段目 (jobs_k_t1.json): P58 の種 5 を全部の腕で。"""
import json
V = "ENOMOTO_MIP_NOCONST"; B = "b3,b9,nrlow,topass,wcro,lmr,alns,wcf,sfretry,fpit"
A = {"k0": {V: B}}
for n in ("ropkeep", "eqr", "s3gap", "gap1r", "rensf", "wcr", "wcto", "dens"): A["k_" + n] = {V: B + "," + n}
A["k_lit"] = {V: B, "ENOMOTO_T_MIP_LIT_EXPLAIN_BUDGET": "1e9"}          # 衝突の解析で遡る数の上限なし
A["k_tab"] = {V: B, "ENOMOTO_T_MIP_TAB_ROWS_BASE": "1000000000"}         # 根の tableau の行の数の上限なし (BASE・FRAC)
A["k_age"] = {V: B, "ENOMOTO_T_MIP_CUT_AGE_LIMIT": "4000000000", "ENOMOTO_T_MIP_CUT_AGE_PER_ROW": "0"}  # サブ MIP のカットを年齢で外さない (3 つの値)
P = list(dict.fromkeys(x[0] for x in json.load(open("jobs_x22b_t1.json"))))
big = ["neos-1456979", "mzzv11", "hypothyroid-k1", "physiciansched6-2", "uccase9", "h80x6320d", "mc11", "savsched1"]
R = {"k_ropmin": {V: B + ",ropmin"}}
json.dump([[p, s, 300, t, e] for s in (1, 3) for p in big for t, e in {"k0": A["k0"], "k_ropkeep": A["k_ropkeep"], **R}.items()], open("jobs_k_smoke.json", "w"))
json.dump([[p, 5, 120, t, e] for p in P for t, e in A.items()], open("jobs_k_t1.json", "w")); print(len(P), len(P) * len(A))
