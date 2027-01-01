"""段 3a の集計: python3 pathsum.py <結果.jsonl> → hit.json と表。
道筋が同じ = 印の行が短い方の終わりまで全部一致し、両方が終わった走なら状態・節の数・目的値も同じ。def と def2 が割れる問題は数えず、名前を出す。
印の行が 0 本の問題 (30 秒で根の LP に届かない) は「分からない」とする。"""
import json, sys, collections
from arms import A
D = {(d["p"], d["arm"]): d for d in map(json.loads, open(sys.argv[1]))}
def same(x, y):
    n = min(len(x["lines"]), len(y["lines"]))
    if x["lines"][:n] != y["lines"][:n]: return False
    a, b = x["r"], y["r"]
    if a and b: return len(x["lines"]) == len(y["lines"]) and all(a[k] == b[k] for k in ("status", "nodes", "objective"))
    if a or b:  # 片方だけ 30 秒で終わった: 終わった方の印が、止めた方より短ければ道筋が違う
        f, u = (x, y) if a else (y, x); return len(f["lines"]) >= len(u["lines"])
    return True
P = sorted({p for p, a in D if (p, "def2") in D}); split = [p for p in P if not same(D[p, "def"], D[p, "def2"])]; none = [p for p in P if not D[p, "def"]["lines"] and not D[p, "def"]["r"]]
for k, d in D.items():
    if d["rc"] not in (0, -9): print("異常", k, d["rc"])
H = {}
for a in A:
    Q = [p for p in P if (p, a) in D and p not in split and p not in none]; H[a] = [p for p in Q if not same(D[p, "def"], D[p, a])]
    if Q: print(a, "比べた", len(Q), "変わった", len(H[a]), " ".join(H[a]))
print("問題", len(P), "既定が割れた", split, "\n分からない", none)
json.dump(dict(hit=H, split=split, none=none), open("hit.json", "w"), indent=0)
