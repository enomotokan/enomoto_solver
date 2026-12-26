"""数えの入力: P58 と 240 問の、1T の根の下界 L と解 U (最小化の向きに直さず、元の向きのまま) を手元の記録から集めて inputs.json に書く。python3 inp.py
240 問は sidebyside_20261224 (600 秒、版 a705edf3b9)、残りの 16 問は removeC_20261224/res_s1t.jsonl (300 秒)。1T に解がなければ 4T の解を使い、u_from に残す。
root_t (根の終わりの秒) は記録にないので、U は終わりの解。根の終わりの解は候補だけ走らせて確かめる。"""
import json
from pathlib import Path
A = Path(__file__).resolve().parents[1]; R = {}
for f in ["Ei45", "FKBv", "FVQq", "GGo5", "SBQUOT", "s0"]:
    for r in map(json.loads, open(A / f"sidebyside_20261224/res_{f}.jsonl")): R.setdefault(r["problem"], {})[r["cfg"]] = r["result"]
for r in map(json.loads, open(A / "removeC_20261224/res_s1t.jsonl")): R.setdefault(r["problem"], {}).setdefault("def_t1", r["result"])
O, skip = {}, {}
for p, d in sorted(R.items()):
    a = d["def_t1"]; b = d.get("def_t4", {}); u, fr = (a["objective"], "1T") if a["objective"] is not None else (b.get("objective"), "4T"); l = a.get("root_bound"); shut = a["status"] == "optimal" and a["nodes"] == 0
    if l is None and a["status"] == "time_limit" and a["nodes"] == 0: l = a["bound"]  # 根が終わらなかった問題は終わりの下界
    why = "実行不能" if a["status"] == "infeasible" else "解がない" if u is None else "根で閉じた" if shut else "根の下界がない" if l is None or abs(l) > 1e19 else "根で閉じた" if abs(u - l) <= 1e-4 * max(1e-9, abs(u)) else None
    if why: skip[p] = why; continue
    O[p] = dict(L=l, U=u, u_from=fr, status=a["status"], nodes=a["nodes"], lp=a["root_lp_value"], first=a["first_solution_objective"], first_t=a["first_solution_time"], lp_t=a["root_lp_time"])
json.dump(dict(use=O, skip=skip), open(Path(__file__).with_name("inputs.json"), "w"), ensure_ascii=False, indent=0)
from collections import Counter
print(len(R), "使う", len(O), "除く", Counter(skip.values()), "4T の解", sum(v["u_from"] == "4T" for v in O.values()), "根が終わらず", sum(v["nodes"] == 0 for v in O.values()))
