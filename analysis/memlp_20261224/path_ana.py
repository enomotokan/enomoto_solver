"""元の版 (mp_base) と直した版 (mp_new) の道筋の一致 (状態・目的値・ノード数・TICKSUM の手間と LP 反復) と、mt_* の交互の走の秒の比。
python3 analysis/memlp_20261224/path_ana.py res_path1.jsonl"""
import gzip, json, math, re, sys  # 2 つ目の引数: 直した版の札 (既定 mp_new)
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
NEW = sys.argv[2] if len(sys.argv) > 2 else "mp_new"
BASE = sys.argv[3] if len(sys.argv) > 3 else "mp_base"
R = {(r["problem"], r["tag"]): r for r in map(json.loads, open(D / sys.argv[1]))}
def key(p, t):
    r = R[p, t]["result"]
    lg = gzip.open(L / f"{t}_{p}_s1_ours.log.gz", "rt", errors="replace").read()
    return (r["status"], r["objective"], r["nodes"], re.findall(r"^TICKSUM .*", lg, re.M))
ng = 0
for p in sorted({k[0] for k in R if k[1] == BASE}):
    a, b = key(p, BASE), key(p, NEW)
    if a != b or not a[3]: ng += 1; print("違い", p, a, b)
print("道筋を比べた問題", len({k[0] for k in R if k[1] == BASE}), "違い", ng)
S = []
for p in sorted({k[0] for k in R if k[1].startswith("mt_")}):
    v = [R[p, f"mt_new{k}"]["result"]["time"] / R[p, f"mt_base{k}"]["result"]["time"] for k in range(1, 6)]
    g = math.exp(sum(map(math.log, v)) / 5); S += [math.log(g)]
    print(p, f"新/元 {g:.3f}", " ".join(f"{x:.3f}" for x in v), "元の秒", round(R[p, "mt_base1"]["result"]["time"], 2))
if S: print(f"相乗平均 {math.exp(sum(S) / len(S)):.3f}")
