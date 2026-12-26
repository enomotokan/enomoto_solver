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
# 2 段目 (jobs_k_scr2.json): 種 5 で道筋の変わった問題と、前に害の記録がある問題だけ、種 17〜20 を足す。wcto は nw04 の害で外し、lit は道筋が 1 つも変わらないので足さない
S2 = {"eqr": "mc11 mzzv42z h80x6320d rout neos-911970 sp150x300d physiciansched6-2 roll3000 swath1",
      "rensf": "neos5 dcmulti noswot pk1 binkar10_1 mik-250-20-75-4 swath1 mas76 timtab1 neos-911970",
      "wcr": "swath1 30n20b8", "gap1r": "khb05250 beavma exp-1-500-5-5", "s3gap": "khb05250 neos-3083819-nubu exp-1-500-5-5 beavma",
      "dens": "misc07 neos-860300", "age": "eil33-2 swath1 roll3000 mik-250-20-75-4 neos-911970 neos5", "tab": "physiciansched6-2 30n20b8 mzzv42z"}
S2 = {k: v.split() for k, v in S2.items()}
assert all(p in P for v in S2.values() for p in v), [p for v in S2.values() for p in v if p not in P]
dump("scr2", [[p, s, 120, t, e] for s in range(17, 21) for p in P if any(p in v for v in S2.values())
              for t, e in [("k0", {})] + [("k_" + n, A["k_" + n]) for n, v in S2.items() if p in v]])
# 束の確かめ (next.md 4.8)。A = all-sub のほか全部、B = A + all-sub。1T は種 45〜48 (120 秒、4 並列)、4T は種 5・6 (300 秒、直列、腕は 1T で通ったほうだけ)
BA = {V: "ropkeep,eqr,gap1r,dens", **A["k_lit"], **A["k_age"], **A["k_tab"]}; BB = {**BA, **AS}
for s in range(45, 49): dump(f"b{s}", [[p, s, 120, t, e] for p in P for t, e in (("k0", {}), ("k_bA", BA), ("k_bB", BB))])
for n, e in (("A", BA), ("B", BB)): dump(f"b4t{n}", [[p, s, 300, t, {**x, "THREADS": "4"}] for s in (5, 6) for p in P for t, x in (("k04", {}), (f"k_b{n}4", e))])
# HEAD5 の追加の確かめ (next.md 5 節)。jobs_k_out.json = P58 の外 (240 問の記録 def_t1 で 5〜180 秒に解けた問題)、jobs_k_big.json = 大きい問題 (run_pre_rss.py の形)
R = [json.loads(l) for l in open("../lpstrong_20261218/res240_all.jsonl")]
BIG = "neos-3402294-bobin gfd-schedulen180f7d50m30k18 neos-631710 ex10 supportcase7 neos-4413714-turia netdiversion neos-5052403-cygnet bab2 roi5alpha10n8 savsched1 buildingenergy supportcase19 neos-5104907-jarama neos-2075418-temuka square41".split()
OUT = [r["problem"] for r in R if r["cfg"] == "def_t1" and r["problem"] not in P and r["problem"] not in BIG and r["result"]["status"] in ("optimal", "infeasible") and 5 < r["result"]["time"] < 180]
AB = (("k0", {}), ("k_bA", BA), ("k_bB", BB))
dump("out", [[p, 1, 120, t, e] for p in OUT for t, e in AB]); print(len(OUT), OUT)
dump("big", [[p, "ours", 1, 300, "g" + t, e] for p in BIG for t, e in AB])
