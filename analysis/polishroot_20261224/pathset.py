"""P58 で種ごとに引き金の引かれた問題・道筋の変わった問題を出す。
python pathset.py jobs <置き場>    種 2・3 の a の作業表 (引き金の引かれた問題だけ) を 4 つに分けて書く
python pathset.py serial          直列の比べの作業表 jobs_cmp.json (変わる問題 × 種 1〜3 + 変わらない 10 問) と jobs_heavy23.json を書く"""
import gzip, json, os, re, sys
L = lambda f: [json.loads(l) for l in open(f)] if os.path.exists(f) else []
rd = lambda t, p, s: gzip.open(f"logs/{t}_{p}_t1_s{s}.log.gz", "rt", errors="replace").read()
inc = lambda t: re.findall(r"new incumbent (\S+) at node (\d+)", t)
B = {(r["problem"], r["seed"]): r["result"] for r in L("res_p58def.jsonl") + L("res_p58def23.jsonl")}
A = {(r["problem"], r["seed"]): r["result"] for r in L("res_p58arm.jsonl") + L("res_p58a23.jsonl") if r["tag"] == "p58a"}
V = {"ENOMOTO_MIP_POLISH_STATS": "v"}; a = {**V, "ENOMOTO_MIP_POLISH_ROOT": "a"}
if sys.argv[1] == "jobs":
    J = [[p, s, 120, 1, "p58a", a] for (p, s) in sorted(B) if s > 1 and "POLISH_NEED:" in rd("p58def", p, s)]
    print("引き金の引かれた (問題, 種) 2・3:", len(J))
    for k in range(4): json.dump(J[k::4], open(f"{sys.argv[2]}/p58a23_{k}.json", "w"))
else:
    ch = {}
    for (p, s), r in sorted(A.items()):
        b = B[p, s]; i, j = inc(rd("p58def", p, s)), inc(rd("p58a", p, s)); k = min(len(i), len(j))
        same = (b["nodes"] == r["nodes"] and i == j) if b["status"] == r["status"] == "optimal" else i[:k] == j[:k]
        if not same: ch.setdefault(p, []).append(s)
    for p, s in ch.items(): print("変わる", p, s)
    print("変わる問題", len(ch), "種ごと", [sum(s in v for v in ch.values()) for s in (1, 2, 3)])
    un = sorted(p for p in {q for q, _ in B} if p not in ch and all(B.get((p, s), {}).get("status") == "optimal" and 2 <= B[p, s]["time"] <= 90 for s in (1, 2, 3)))
    un = sorted(un, key=lambda p: ("POLISH_NEED:" not in rd("p58def", p, 1), p))[:10]; print("変わらない確かめ", un)
    J = []
    for s in (1, 2, 3):
        for n, p in enumerate(sorted(ch) + un):
            q = [[p, s, 120, 1, "cmp_def", {}], [p, s, 120, 1, "cmp_a", {"ENOMOTO_MIP_POLISH_ROOT": "a"}]]; J += q if (n + s) % 2 else q[::-1]
    json.dump(J, open("jobs_cmp.json", "w")); print("直列", len(J))
    C = {"ENOMOTO_MIP_ROOTLP_CRASH": "t"}; H = []
    for s in (2, 3):
        for p in ("dano3_5", "uccase9", "neos-5195221-niemur"): H += [[p, s, 300, 1, "h_def", V], [p, s, 300, 1, "h_a", a]]
        H += [["neos-873061", s, 300, 1, "h_t", {**V, **C}], ["neos-873061", s, 300, 1, "h_ta", {**a, **C}]]
    json.dump(H, open("jobs_heavy23.json", "w"))
