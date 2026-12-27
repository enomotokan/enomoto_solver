"""neos-1456979 4T の害の確かめ (選びに使っていない種 4〜9、既定と 1vhcen を交互、300 秒、版 v32) → jobs_1456.json"""
import json
A = [("def", "0"), ("n", "1vhcen")]
J = [["neos-1456979", s, 300, 4, a, {"ENOMOTO_MIP_DWBOUND": v}] for s in range(4, 10) for a, v in (A if s % 2 == 0 else A[::-1])]
json.dump(J, open("jobs_1456.json", "w"), indent=0); print(len(J))
