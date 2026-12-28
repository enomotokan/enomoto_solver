"""rep.jsonl の 2 回が同じか (秒を除いた行と目的値): python3 repcmp.py"""
import collections, json, re
D = collections.defaultdict(dict)
for l in open("rep.jsonl"): r = json.loads(l); D[r["p"]][r["suf"]] = r
def n(x):  # 秒 (行の頭・t=・…s) を落とす
    x = re.sub(r"^-?[\d.]+ ", "", x); return re.sub(r"\b(t|setup|total|ftran|rows|btran|update|refactor|assemble|numeric)=[\d.]+s?|\d+\.?\d*s\b", "", x)
for p, d in D.items():
    a, b = d["rep1"], d["rep2"]; A, B = [n(x) for x in a["L"]], [n(x) for x in b["L"]]; k = next((i for i, (x, y) in enumerate(zip(A, B)) if x != y), None)
    print(p, a["t"], b["t"], a["res"], b["res"], "行", len(A), len(B), "一致" if A == B else f"違い {k}", "試し" if any("two-phase" in x for x in A) else "試しなし")
    if A != B and k is not None: print("   ", A[k][:250]); print("   ", B[k][:250])
