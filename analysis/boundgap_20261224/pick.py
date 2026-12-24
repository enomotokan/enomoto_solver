"""手順 3 の問題の選び方 (走らせる前に決めた): 母集団 U = 負けの一覧 (step1.py の 1T、A かつ B) ∪ 1T で HiGHS だけ解けた問題
(rel240f の当方が時間切れ・rel240d の HiGHS が最適。最適値のあるもの)。random.Random(20261224).sample で 36 問。並びも同じ乱数。"""
import json, random
import step1 as S
F = S.rows("rel240f_20261223", {"def_t1"}); D = S.rows("rel240d_20261209", {"highs_t1"})
lose = json.load(open("losers_t1.json"))
only = sorted(p for p, s in S.solu.items() if s.get("value") is not None and (p, "def_t1") in F and S.tl(F[(p, "def_t1")]) and (p, "highs_t1") in D and D[(p, "highs_t1")]["result"]["status"] == "Optimal")
U = sorted(set(lose) | set(only))
pick = random.Random(20261224).sample(U, 36)
json.dump({"lose": sorted(lose), "highs_only": only, "pick": pick}, open("problems.json", "w"), indent=0)
print(len(lose), len(only), only, len(U)); print(pick, sum(p in only for p in pick))
