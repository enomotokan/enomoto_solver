"""rootscan の 2 組を比べる: python3 cmpscan.py a.jsonl 腕a b.jsonl 腕b。サブ MIP の列 (自由列・状態・ノード・目的・下界・手間・札・指紋・暫定解) と木の始まりの下界・上界が違う問題を出す"""
import json, sys
def rd(f, a): return {r["p"]: r for r in map(json.loads, open(f)) if r["arm"] == a}
A, B = rd(*sys.argv[1:3]), rd(*sys.argv[3:5])
def tr(r): return (r["tree"] or "done").split(" lb ")[-1]
bad = [p for p in A if p in B and (A[p]["sub"] != B[p]["sub"] or tr(A[p]) != tr(B[p]))]
print("同じ", len([p for p in A if p in B]) - len(bad), "違う", len(bad))
for p in bad:
    k = next((i for i, (x, y) in enumerate(zip(A[p]["sub"], B[p]["sub"])) if x != y), None)
    print(p, "| 最初の違い", k, A[p]["sub"][k] if k is not None else len(A[p]["sub"]), "->", B[p]["sub"][k] if k is not None else len(B[p]["sub"]), "|", tr(A[p]), "->", tr(B[p]), "|", [c[:330] for c in B[p].get("cont", [])])
