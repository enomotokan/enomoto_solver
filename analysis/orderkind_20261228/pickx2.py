"""後半の範囲を広げる問題選び。python3 pickx2.py list → 88 問の名前 / python3 pickx2.py <門の行のファイル> → problems_x2.json・jobs_x2_t1.json
候補 = res_kscan.jsonl (1T・種 1・60 秒) で解けた問題のうち、240 問の外で、P58・組 A・29 問に無く、×1 で門が開く物。後半の 2 問と合わせて 15 問まで、乱数 (種 1) で選ぶ。種 1・2。"""
import json, random, re, sys
B = set(json.load(open("../rel240e_20261218/problems.json"))["all"]); C = json.load(open("problems_conf.json"))
used = {q.split("__")[0] for q in json.load(open("decide_h.json"))} | set(C)
U = sorted({r["problem"] for r in map(json.loads, open("../objub_20261226/res_kscan.jsonl")) if r["result"]["status"].lower() == "optimal"} - used)
E = [p for p in U if p not in B]  # 88 問
if sys.argv[1] == "list": print("\n".join(E)); sys.exit()
G = {l.split()[0]: (m := re.search(r"shuffled \S+; (\w+)", l)) and m[1] for f in ("gate_240.txt", sys.argv[1]) for l in open(f)}
N0 = json.load(open("problems_x1.json"))["new"]; O = [p for p in E if G.get(p) == "open"]
N = sorted(random.Random(1).sample(O, min(len(O), 15 - len(N0))))
A = [("kx_def", {}), ("kx_h", {"ENOMOTO_MIP_REORDER": "h"})]
J = [[p, k, 60, t, {"THREADS": 1, **e}] for k in (1, 2) for i, p in enumerate(N) for t, e in (A if (i + k) % 2 else A[::-1])]
print("広げた範囲", len(E), "判断が出ない", [p for p in E if not G.get(p)], "開いた", len(O), O); print("選んだ", len(N), N, "本数", len(J))
json.dump({"unused": U, "open2": O, "new2": N}, open("problems_x2.json", "w"), indent=0); json.dump(J, open("jobs_x2_t1.json", "w"))
