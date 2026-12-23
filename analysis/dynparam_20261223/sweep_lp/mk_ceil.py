"""天井の計測の仕事の一覧を作る: jobs_ceil13.json (候補 1〜3)・jobs_ceil5.json (候補 5)・jobs_ceil4.json (候補 4)"""
import json
A = {"def": {}}
for s, f in (("h", 0.5), ("d", 2.0)):
    A["g1" + s] = {"ENOMOTO_T_U_HYPER_ABORT": 0.25 * f, "ENOMOTO_FTRAN_U_HYPER": 0.1 * f, "ENOMOTO_FTRAN_U_HYPER_TAU": 0.1 * f}
    A["g2" + s] = {"ENOMOTO_T_BTRAN_HYPER_FRACTION": 0.1 * f, "ENOMOTO_BTRAN_L_SCATTER": 0.1 * f}
    A["g3" + s] = {"ENOMOTO_T_PRICE_LIST_DENSITY": 0.1 * f, "ENOMOTO_T_PRICE_DENSE_RESULT": 1.0 * f, "ENOMOTO_T_XB_LIST_DENSITY": 0.3 * f}
NL = {"ran14x18-disj-8": 5000, "neos-1456979": 1000, "cvs16r128-89": 200, "bppc4-08": 8000}  # 時間切れの問題はノード数で止める
ex = lambda p, e: {k: str(v) for k, v in {**e, **({"ENOMOTO_MIP_NODE_LIMIT": NL[p]} if p in NL else {})}.items()}
def jobs(ps, arms, seeds, reps):
    out = []; n = 0; ks = list(arms)
    for r in range(1, reps + 1):
        for s in seeds:
            for p in ps:
                for i in range(len(ks)):  # 腕の順は問題・回ごとにずらす
                    k = ks[(i + n) % len(ks)]; out.append([p, s, 300, k, r, ex(p, arms[k])])
                n += 1 if len(ks) < 4 else 3
    return out
P13 = ["neos-860300", "ran14x18-disj-8", "neos-911970", "dcmulti", "30n20b8", "roll3000", "binkar10_1", "rout", "qiu", "mzzv42z", "noswot", "neos-1456979"]
P5 = ["10teams", "neos17", "cvs16r128-89", "30n20b8", "neos-911970", "mzzv42z", "bppc4-08", "physiciansched6-2"]
json.dump(jobs(P13, A, [1], 3), open("jobs_ceil13.json", "w"))
json.dump(jobs(P5, {f"piv{k}": {"ENOMOTO_PIVOT_SEARCH_LIMIT": k} for k in (64, 8, 16)}, [1, 2, 3], 1), open("jobs_ceil5.json", "w"))
P4 = ["neos5", "assign1-5-8", "mik-250-20-75-4", "gen-ip054", "binkar10_1", "nw04", "neos-3083819-nubu", "h80x6320d", "neos-911970", "qiu", "misc07", "timtab1"]  # 遅れの多い問題と検査の重い問題
NL.update({"neos5": 100000, "assign1-5-8": 50000, "gen-ip054": 150000, "timtab1": 20000})
json.dump(jobs(P4, {f"cut{k}": {"ENOMOTO_T_EXT_CUTOFF_EVERY": k} for k in (8, 2, 4, 16)}, [1, 2], 1), open("jobs_ceil4.json", "w"))
