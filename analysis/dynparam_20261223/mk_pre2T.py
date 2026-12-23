"""sweep_pre2.md: 道筋の変わった (両方最適の) 組と状態の違う組だけを直列で測る jobs_pre2T.json を作る。同じ問題・種の腕は続けて、頭に a_base。DYNCOUNT は付けない。"""
import sys; ARMS = "a_rrc3 a_rrc7 a_sp10 a_sp40 a_spinf b_fix b_tro b_trs b_sgo b_sgs".split(); sys.argv = ["x"]
from pre2_ana import P, log, path, json, D
J, tot = {}, 0
for (arm, p, sd), r in P.items():
    b = P.get(("a_base", p, sd))
    if arm == "a_base" or not b: continue
    o = [x["result"]["status"] == "optimal" for x in (b, r)]
    if not any(o) or (all(o) and path(b, log(("a_base", p, sd))[0]) == path(r, log((arm, p, sd))[0])): continue
    env = {k: v for k, v in r["env"].items() if k != "ENOMOTO_MIP_DYNCOUNT"}
    if (p, sd) not in J: J[p, sd] = [[p, "ours", sd, r["tl"], "T_a_base", {}]]; tot += b["result"]["time"]
    J[p, sd].append([p, "ours", sd, r["tl"], "T_" + arm, env]); tot += r["result"]["time"]
j = [x for k in sorted(J) for x in J[k]]
json.dump(j, open(D / "jobs_pre2T.json", "w")); print(len(J), "組", len(j), "本", round(tot / 60, 1), "分 (並列での秒)")
