"""cap_scan.py の結果から、上限に着いた問題を場所ごとに並べる。python3 cap_tab.py 結果.jsonl"""
import json, sys, collections
R = [json.loads(l) for l in open(sys.argv[1])]
print("本数", len(R), "数えなし", [d["problem"] for d in R if not d["found"]])
T = collections.defaultdict(lambda: collections.defaultdict(list)); C = collections.Counter()
for d in R:
    b, _, q = d["problem"].partition("__")
    for k, (n, h, _) in d["cap"].items():
        if n: C[k, q or "x1"] += 1
        if h: T[k][q or "x1"].append(f"{b} {h}/{n}")
for k in sorted({k for k, _ in C}):
    print("##", k)
    for q in sorted({q for a, q in C if a == k}): print(f"  {q}: 着いた {len(T[k][q])} / 通った {C[k, q]}  " + "、".join(T[k][q]))
