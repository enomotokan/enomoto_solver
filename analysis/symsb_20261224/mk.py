"""作業表: P58 と、対称性の重い問題 (orbpp_20261121/scan.jsonl で生成元が見つかり、軌道の列が自由な列の 25% 以上・非零 10 万以下のものから
乱数の種 1 で 40 問 + 名指しの 9 問)。1T・120 秒・種 1、診断つき"""
import json, random, re
A = "/home/user/enomoto_solver/analysis/"
p58 = list(dict.fromkeys(x[0] for x in json.load(open(A + "tenteams_20261224/jobs_p58_s2.json"))))
C = []
for r in map(json.loads, open(A + "orbpp_20261121/scan.jsonl")):
    t = "\n".join(r.get("lines", []))
    a = re.search(r"(\d+) generators, \d+ orbits on (\d+) columns", t); b = re.findall(r"free columns \d+ -> (\d+), nonzeros \d+ -> (\d+)", t)
    if r.get("stop") == "sym" and a and b and int(a[2]) >= .25 * int(b[-1][0]) and int(b[-1][1]) <= 100000: C.append(r["problem"])
print("候補", len(C)); random.Random(1).shuffle(C)
add = ["neos-1330346", "neos-555343", "neos-1324574", "cod105", "wachplan", "supportcase40", "cvs16r70-62", "fhnw-binpack4-4", "neos-826650"]
sym = [q for q in dict.fromkeys(add + C[:40]) if q not in p58]
json.dump({"p58": p58, "sym": sym}, open("sets.json", "w")); print(len(p58), len(sym), sym)
J = [[q, 1, 120, "diag", {"ENOMOTO_MIP_SYMSB_DIAG": "1"}] for q in p58 + sym]
for i in range(4): json.dump(J[i::4], open(f"jobs_{i}.json", "w"))
