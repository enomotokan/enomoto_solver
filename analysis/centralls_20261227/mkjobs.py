"""作業表を作る: python3 mkjobs.py 出力 スレッド 秒 種,種 腕,腕 問題,問題。腕は def か CENTRALLS の文字。種ごとに腕の順を入れ替える"""
import json, sys
out, th, tl, seeds, arms, probs = sys.argv[1:7]
J = []
for i, p in enumerate(probs.split(",")):
    for k, s in enumerate(seeds.split(",")):
        a = arms.split(",")
        for x in (a if (i + k) % 2 == 0 else a[::-1]):
            e = {} if x == "def" else {"ENOMOTO_MIP_CENTRALLS": x}
            if th != "1": e["THREADS"] = th
            J.append([p, "ours", int(s), float(tl), f"{x}_t{th}_{tl}", e])
json.dump(J, open(out, "w"), ensure_ascii=False)
