"""次の束の候補の 1T の仕事 (4 並列、手間で比べる): python3 mk_k.py。既定は 13 個の入った先端 (af3e258e91 以降)。順は HEAD5 の指示 (ropkeep → all-sub → 残り)。
jobs_k_smoke.json = ropkeep の動きの確かめ (大きい問題、300 秒)、jobs_k_s13〜s16.json = P58 の新しい種で k0・all-sub・ropkeep (120 秒)、jobs_k_scr.json = 残りの候補のふるい (種 5、120 秒)。"""
import json
V = "ENOMOTO_MIP_NOCONST"; O = "ENOMOTO_T_MIP_"
RK, AS = {V: "ropkeep"}, {"ENOMOTO_MIP_OUTCOME_PRE": "all-sub"}
A = {"k_lit": {O + "LIT_EXPLAIN_BUDGET": "1e9"}}                         # 衝突の解析で遡る数の上限なし
for n in ("eqr", "rensf", "wcr", "wcto", "s3gap", "gap1r", "dens"): A["k_" + n] = {V: n}
A["k_age"] = {O + "CUT_AGE_LIMIT": "4000000000", O + "CUT_AGE_PER_ROW": "0"}  # サブ MIP のカットを年齢で外さない (3 つの値)
A["k_tab"] = {O + "TAB_ROWS_BASE": "1000000000"}                          # 根の tableau の行の数の上限なし (BASE・FRAC)
P = list(dict.fromkeys(x[0] for x in json.load(open("jobs_x22b_t1.json"))))
def dump(n, j): json.dump(j, open(f"jobs_k_{n}.json", "w")); print(n, len(j))
SM = [("neos-1456979", s) for s in (1, 3, 7)] + [(p, s) for p in ("mzzv11", "hypothyroid-k1", "physiciansched6-2", "uccase9", "h80x6320d") for s in (1, 3)]
dump("smoke", [[p, s, 300, t, e] for p, s in SM for t, e in (("k0", {}), ("k_ropkeep", RK), ("k_ropmin", {V: "ropmin"}))])
for s in range(13, 17): dump(f"s{s}", [[p, s, 120, t, e] for p in P for t, e in (("k0", {}), ("k_allsub", AS), ("k_ropkeep", RK))])
dump("scr", [[p, 5, 120, t, e] for p in P for t, e in {"k0": {}, **A}.items()])
