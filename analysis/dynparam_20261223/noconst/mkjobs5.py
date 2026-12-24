"""束の判定の 4T: P58 4T 300 秒、def・b1・b2 を同じ (問題, 種) で続けて (HEAD5 の仕事 4)。python3 mkjobs5.py <種> → jobs5_s<種>.json
版は 0c90594b2 (tau・cwork・clen を抜いた後。溜めの診断入り)。種 1 は Eug、種 2 は TABROWS。def の none は知らない名前 (値は既定のまま、診断だけ出る)"""
import json, sys
s = int(sys.argv[1]); P = list(dict.fromkeys(j[0] for j in json.load(open("../jobs_b5_p58.json")))); assert len(P) == 58
J = [[p, "ours", s, 300, "NC5_" + a, {"THREADS": 4, "ENOMOTO_MIP_NOCONST": e}] for p in P for a, e in (("def", "none"), ("b1", "b1"), ("b2", "b2"))]
json.dump(J, open(f"jobs5_s{s}.json", "w")); print(len(J), J[0])
