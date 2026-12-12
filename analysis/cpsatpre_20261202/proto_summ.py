"""res_proto.jsonl (引数で別の結果、例: res_symk.jsonl) を腕ごとに def と比べる (proto_summ.txt・proto_summ_symk.txt)。
時間は最適で終えた組の秒、終えなければ 60 秒 + 相対ギャップ (目的と境界)。既知の最適 (solu.json) と違う最適は「誤答」とする。
"""
import json
import sys
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOLU = json.loads((REPO / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((REPO / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
R = [json.loads(l) for l in (HERE / (sys.argv[1] if len(sys.argv) > 1 else "res_proto.jsonl")).read_text().splitlines() if l.strip()]
by = {(r["problem"], r["threads"], r["arm"]): r for r in R}


def show(r):
    x = r["result"]
    if x is None:
        return "落ちた"
    if x["status"] == "optimal":
        return f"最適 {x['time']:6.1f}s"
    o, b = x["objective"], x["bound"]
    if o is None:
        return "解なし"
    gap = abs(o - b) / max(1e-9, abs(o)) if b is not None and math.isfinite(b) else float("inf")
    return f"未了 gap {gap:7.2%}"


def wrong(r):
    x = r["result"]
    v = SOLU.get(r["problem"])
    v = v.get("value") if isinstance(v, dict) and v.get("kind") == "opt" else None
    if x is None or v is None or x["status"] != "optimal":
        return False
    return abs(x["objective"] - v) > 1e-6 * (1 + abs(v))


arms = []
for r in R:
    if r["arm"] != "def" and r["arm"] not in arms:
        arms.append(r["arm"])
nw = sum(wrong(r) for r in R)
print(f"{len(R)} 回、既知の最適と違う最適 {nw} 回")
for a in arms:
    print(f"\n## {a}\n")
    for (p, th, arm), r in sorted(by.items()):
        if arm != a:
            continue
        d = by.get((p, th, "def"))
        eff = "; ".join(l.replace("MIP: ", "")[:110] for l in r["log"] if any(k in l for k in ("SYMAMO", "DOMIMPL", "dominated", "equivalence pass", "DOMGEN")))[:330]
        print(f"{p:26s} {th}T  def {show(d) if d else '-':18s} {a} {show(r):18s} {'誤答!' if wrong(r) else ''} | {eff}".rstrip())
