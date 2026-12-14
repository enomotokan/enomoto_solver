"""determ.py の 2 つの出力を比べる: python analysis/sepstate_20261214/cmp.py a.jsonl b.jsonl。
両方が最適・実行不能の問題で、状態・目的値・ノード数・LP の反復が全部同じかを見る"""
import json, sys
A = {json.loads(l)["problem"]: json.loads(l) for l in open(sys.argv[1])}
B = {json.loads(l)["problem"]: json.loads(l) for l in open(sys.argv[2])}
S = ("optimal", "infeasible")
same, diff, skip = 0, [], 0
for p in sorted(set(A) & set(B)):
    a, b = A[p], B[p]
    if a["status"] not in S or b["status"] not in S:
        skip += 1
        if a["status"] != b["status"] and (a["status"] in S or b["status"] in S):
            diff.append((p, a["status"], b["status"]))
        continue
    if (a["status"], a["objective"], a["nodes"], a.get("lp_iterations")) == (b["status"], b["objective"], b["nodes"], b.get("lp_iterations")):
        same += 1
    else:
        diff.append((p, (a["status"], a["objective"], a["nodes"], a.get("lp_iterations")), (b["status"], b["objective"], b["nodes"], b.get("lp_iterations"))))
print(f"一致 {same}、食い違い {len(diff)}、時間切れで比べない {skip}")
for d in diff:
    print("  ", d)
