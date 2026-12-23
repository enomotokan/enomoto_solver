"""段 3 の測り (README §4): 当たる 12 問 + 対照 3 問 × 腕 7 (3 つの値の半分・2 倍と def) × 種 1〜3、1T・300 秒、全腕 DET1T=onilkWPF。
python3 plan3.py → jobs3_s<種>.json (種ごとに分ける。同じ (問題, 種) の腕は続けて)"""
import json
HIT = ["noswot", "neos5", "gen-ip054", "supportcase26",          # 効いた割合が閾値未満の判定がある (dc.md)
       "mik-250-20-75-4", "rout", "eil33-2", "timtab1", "pk1", "swath1", "neos17",  # 時間の予算で止めた
       "neos-3627168-kasai"]                                    # 予算なしで大きく得 (proofcmp 6 節、P58 の外)
CTRL = ["blend2", "neos-860300", "mas76"]                       # 判定はあるが閾値・予算にほぼ当たらない (dc.md の数え)
P = "ENOMOTO_T_MIP_TREE_SEP_"
ARMS = [("def", {}), ("rh", {P + "RATE": "0.1"}), ("rd", {P + "RATE": "0.4"}),
        ("th", {P + "TIME_FRAC": "0.05"}), ("td", {P + "TIME_FRAC": "0.2"}),
        ("lh", {P + "LP_FRAC": "0.125"}), ("ld", {P + "LP_FRAC": "0.5"})]
for s in (1, 2, 3):
    jobs = [[p, "ours", s, 300, f"treesep_{a}", dict(e, ENOMOTO_MIP_DET1T="onilkWPF")] for p in HIT + CTRL for a, e in ARMS]
    json.dump(jobs, open(f"jobs3_s{s}.json", "w"))
    print(s, len(jobs))
