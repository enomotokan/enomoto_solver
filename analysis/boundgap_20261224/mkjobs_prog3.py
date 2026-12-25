"""既定・伸びている間だけ・割合 0.5 の 3 つの形を同じ台で続けて回す作業表。python3 mkjobs_prog3.py <種,...> [n [問題,...]] > jobs.json (n を付けると、直した形 `n` の腕 (札 tn_*) になる)
実時間の守りがあるので、台の違う前の計測 (tf_d・tf_h) とは比べられない。下界の得がある問題を先に、腕の順は種ごとに回す"""
import json, sys
P = ["thor50dday", "nursesched-medium-hint03", "neos-848589", "sing326", "sorrell3", "cmflsp50-24-8-8", "uccase9", "roi5alpha10n8", "snp-02-004-104", "netdiversion", "app1-2",
     "physiciansched3-3", "uccase12", "cryptanalysiskb128n5obj16", "highschool1-aigio", "satellites2-60-fs", "supportcase22", "neos-3216931-puriri", "neos-3402454-bohle"]
A = [("tq_d", {}), ("tq_p", {"ENOMOTO_MIP_CUTPROG": "p"}), ("tq_h", {"ENOMOTO_T_MIP_CUT_TIME_FRAC": "0.5"})]
if len(sys.argv) > 2: A = [("tn_d", {}), ("tn_n", {"ENOMOTO_MIP_CUTPROG": "n"}), A[2]]; A[2] = ("tn_h", A[2][1])
if len(sys.argv) > 3: P = sys.argv[3].split(",")
J = [[t, p, "ours", s, 300, e] for s in map(int, sys.argv[1].split(",")) for p in P for t, e in A[(s - 1) % 3:] + A[:(s - 1) % 3]]
print(json.dumps(J, indent=0))
