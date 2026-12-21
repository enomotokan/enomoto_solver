"""buildtime.jsonl を表にする: python bt_table.py [buildtime.jsonl]"""
import json, sys
from pathlib import Path
f = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent / "buildtime.jsonl"
R = {}
for l in open(f):
    r = json.loads(l)
    R[(r["problem"], r["cfg"])] = r
ps = list(dict.fromkeys(p for p, _ in R))


def g(r, k, i=0):
    v = ((r or {}).get("pretime") or {}).get(k)
    return v.split("/")[i] if v else "-"


print("| 問題 | clq_build 旧来 | 表 | 作った回数 | 根まで 旧来 | 表 | 前処理 旧来 | 表 | 最大 RSS 旧来 (MB) | 表 | rc |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for p in ps:
    d, t = R.get((p, "def")), R.get((p, "tab"))
    print(f"| {p} | {g(d,'clq_build')} | {g(t,'clq_build')} | {g(d,'clq_build',1)}/{g(t,'clq_build',1)} | {g(d,'total')} | {g(t,'total')} | "
          f"{g(d,'@presolve_mip')} | {g(t,'@presolve_mip')} | {d and d['maxrss_mb']} | {t and t['maxrss_mb']} | {d and d['rc']}/{t and t['rc']} |")
