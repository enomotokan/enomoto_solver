"""作り直した b2 (crow1,cppz,kfrac,kmax。cpass・pool を抜いた形) の 4T: P58 4T 300 秒、def・b2 を同じ (問題, 種) で続けて (HEAD5、2026-12-24、FVQq)。python3 mkjobs7.py <種> → jobs7_s<種>.json
版は 0c90594b2 (mkjobs5 と同じ)。def の none は mkjobs5 と同じく知らない名前 (値は既定のまま)。b2 は束の名でなく中身を並べて渡す"""
import json, sys
s = int(sys.argv[1]); P = list(dict.fromkeys(j[0] for j in json.load(open("../jobs_b5_p58.json")))); assert len(P) == 58
J = [[p, "ours", s, 300, "NC7_" + a, {"THREADS": 4, "ENOMOTO_MIP_NOCONST": e}] for p in P for a, e in (("def", "none"), ("b2r", "crow1,cppz,kfrac,kmax"))]
json.dump(J, open(f"jobs7_s{s}.json", "w")); print(len(J), J[0], J[1])
