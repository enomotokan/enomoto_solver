"""段 2 の作業表。108 問を名前の sha256 の順に並べ、問題ごとに ×1・q1・q2、入力ごとに 3 腕 (既定・s・g) を続けて流す。始まりの腕は回す。
6 つに分けて書く (間で push する)。"""
import hashlib, json
F = "../frac_20261226/"
P = {j[0].split("__")[0]: "P58" for j in json.load(open(F + "jobs_qstd_t1.json"))}; P.update({p: "A" for p in json.load(open(F + "ow_problems.json"))["A"]})
json.dump(P, open("problems2.json", "w"), indent=0)
ps = sorted(P, key=lambda p: hashlib.sha256(p.encode()).hexdigest()); A = [("k2_def", {}), ("k2_s", {"ENOMOTO_MIP_REORDER": "s"}), ("k2_g", {"ENOMOTO_MIP_REORDER": "g"})]
J = []
for i, p in enumerate(ps):
    for k, v in enumerate(("", "__q1", "__q2")):
        r = (i + k) % 3; J.append([[p + v, 1, 60, t, {"THREADS": 1, **e}] for t, e in A[r:] + A[:r]])
for c in range(6): json.dump([x for g in J[c * 54:(c + 1) * 54] for x in g], open(f"jobs_s2_c{c}_t1.json", "w"))
print(len(P), len(J) * 3)
